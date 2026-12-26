"""Provider-agnostic LLM calls with cost accounting.

Providers
* anthropic  - official SDK, structured outputs (JSON schema) + prompt caching.
* openai_compatible - any OpenAI-compatible endpoint (vLLM, OpenRouter, ...), JSON mode.

API keys are read from environment variables only (ANTHROPIC_API_KEY, OPENAI_API_KEY or the
variable named in config).
"""

from __future__ import annotations

import asyncio
import json
import os
import random
import time
from dataclasses import dataclass, field

import anthropic


@dataclass
class ModelSpec:
    name: str  # logical name used in config / cache paths
    provider: str
    model: str
    input_per_mtok: float
    output_per_mtok: float
    cache_read_per_mtok: float = 0.0
    cache_write_per_mtok: float = 0.0
    effort: str | None = None
    max_tokens: int = 32000
    base_url: str | None = None
    api_key_env: str | None = None
    use_json_schema: bool = True
    # Output cap for one record = base + per_char * characters (never above max_tokens). A model that starts repeating
    # itself runs to the cap and bills all of it; a cut answer is asked once more with max_tokens.
    cap_base: int | None = None
    cap_per_char: float = 0.0
    # OpenAI-compatible extras (e.g. OpenRouter): pinned provider routing, reasoning switch
    provider_order: list[str] | None = None
    allow_fallbacks: bool = True
    reasoning: bool | None = None
    # Self-hosted endpoints: read the URL from an environment variable (it changes with every server),
    # stream the answer (proxies drop a silent connection long before a slow answer is complete), and
    # allow a long total time per call.
    base_url_env: str | None = None
    stream: bool = False
    timeout_s: float | None = None
    extra_body: dict | None = None  # sent with every request as is, e.g. chat_template_kwargs
    # The server constrains decoding to the schema (Latin script only): no faulty fields, no stray CJK or Cyrillic words.
    constrained: bool = False
    # For small models: ask for the facts first, then for exactly one event per act (see Extractor._facts_then_events).
    two_step: bool = False
    reminder: str | None = None  # appended to every record's message; part of the logged prompt version


@dataclass
class CallResult:
    text: str
    model: str
    input_tokens: int
    output_tokens: int
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    stop_reason: str | None = None
    seconds: float = 0.0
    request_id: str | None = None
    cost_usd: float = 0.0
    extra: dict = field(default_factory=dict)


def cost_of(spec: ModelSpec, r: CallResult) -> float:
    if r.extra.get("provider_cost") is not None:  # cost reported by the router itself (authoritative)
        return float(r.extra["provider_cost"])
    return (
        r.input_tokens * spec.input_per_mtok
        + r.output_tokens * spec.output_per_mtok
        + r.cache_read_tokens * spec.cache_read_per_mtok
        + r.cache_write_tokens * spec.cache_write_per_mtok
    ) / 1e6


class TransientError(Exception):
    pass


class Client:
    def __init__(self, spec: ModelSpec):
        self.spec = spec
        if spec.provider == "anthropic":
            self._a = anthropic.AsyncAnthropic(max_retries=4, timeout=900)
        elif spec.provider == "openai_compatible":
            from openai import AsyncOpenAI  # optional dependency

            base_url = os.environ[spec.base_url_env] if spec.base_url_env else spec.base_url
            self._o = AsyncOpenAI(base_url=base_url, api_key=os.environ.get(spec.api_key_env or "OPENAI_API_KEY"),
                                  **({"timeout": spec.timeout_s} if spec.timeout_s else {}))
        else:
            raise ValueError(f"unknown provider {spec.provider}")

    async def complete(self, system: str, user: str, json_schema: dict | None, history: list[dict] | None = None,
                       max_tokens: int | None = None) -> CallResult:
        t0 = time.time()
        if self.spec.provider == "anthropic":
            r = await self._anthropic(system, user, json_schema, max_tokens)
        else:
            r = await self._openai(system, user, json_schema, history, max_tokens)
        r.seconds = time.time() - t0
        r.cost_usd = cost_of(self.spec, r)
        return r

    async def _anthropic(self, system: str, user: str, json_schema: dict | None, max_tokens: int | None = None) -> CallResult:
        kwargs: dict = dict(
            model=self.spec.model,
            max_tokens=max_tokens or self.spec.max_tokens,
            system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral", "ttl": "1h"}}],
            messages=[{"role": "user", "content": user}],
        )
        oc: dict = {}
        if self.spec.effort:
            oc["effort"] = self.spec.effort
        if json_schema is not None and self.spec.use_json_schema:
            oc["format"] = {"type": "json_schema", "schema": json_schema}
        if oc:
            kwargs["output_config"] = oc
        try:
            async with self._a.messages.stream(**kwargs) as stream:
                msg = await stream.get_final_message()
        except (anthropic.RateLimitError, anthropic.APIConnectionError, anthropic.InternalServerError) as e:
            raise TransientError(str(e)) from e
        except anthropic.APIStatusError as e:
            if e.status_code >= 500 or e.status_code in (408, 409, 429, 529):
                raise TransientError(str(e)) from e
            raise
        text = "".join(b.text for b in msg.content if b.type == "text")
        u = msg.usage
        return CallResult(
            text=text,
            model=msg.model,
            input_tokens=u.input_tokens or 0,
            output_tokens=u.output_tokens or 0,
            cache_read_tokens=getattr(u, "cache_read_input_tokens", 0) or 0,
            cache_write_tokens=getattr(u, "cache_creation_input_tokens", 0) or 0,
            stop_reason=msg.stop_reason,
            request_id=getattr(msg, "_request_id", None),
        )

    async def _openai(self, system: str, user: str, json_schema: dict | None, history: list[dict] | None = None,
                      max_tokens: int | None = None) -> CallResult:
        extra: dict = {"usage": {"include": True}, **(self.spec.extra_body or {})}
        if self.spec.provider_order:
            extra["provider"] = {"order": self.spec.provider_order, "allow_fallbacks": self.spec.allow_fallbacks}
        if self.spec.reasoning is not None:
            extra["reasoning"] = {"enabled": bool(self.spec.reasoning)}
        kwargs: dict = dict(model=self.spec.model, max_tokens=max_tokens or self.spec.max_tokens, extra_body=extra,
                            messages=[{"role": "system", "content": system}, *(history or []), {"role": "user", "content": user}])
        kwargs["response_format"] = {"type": "json_object"}  # every prompt in this pipeline asks for JSON
        if self.spec.constrained and json_schema is not None:
            kwargs["response_format"] = {"type": "json_schema", "json_schema": {"name": "answer", "strict": True, "schema": json_schema}}
        try:
            if self.spec.stream:
                return await self._openai_stream(kwargs)
            resp = await self._o.chat.completions.create(**kwargs)
        except Exception as e:  # noqa: BLE001 - provider specific; status 4xx other than 408/429 are not retried
            code = getattr(e, "status_code", None)
            if code is not None and 400 <= code < 500 and code not in (408, 409, 429):
                raise
            raise TransientError(str(e)) from e
        if not resp.choices:
            raise TransientError(f"empty response: {getattr(resp, 'error', None)}")
        ch = resp.choices[0]
        u = resp.usage
        ptd = getattr(u, "prompt_tokens_details", None)
        cached = (getattr(ptd, "cached_tokens", 0) or 0) if ptd else 0
        ctd = getattr(u, "completion_tokens_details", None)
        r = CallResult(text=ch.message.content or "", model=resp.model,
                       input_tokens=(u.prompt_tokens or 0) - cached, output_tokens=u.completion_tokens or 0,
                       cache_read_tokens=cached, stop_reason={"length": "max_tokens", "stop": "end_turn"}.get(ch.finish_reason, ch.finish_reason),
                       request_id=getattr(resp, "id", None))
        r.extra = {"provider_cost": getattr(u, "cost", None), "provider": getattr(resp, "provider", None),
                   "reasoning_tokens": (getattr(ctd, "reasoning_tokens", 0) or 0) if ctd else 0}
        return r


    async def _openai_stream(self, kwargs: dict) -> CallResult:
        """The same call, read as a stream. Server timings (llama.cpp sends them) are kept for throughput reports."""
        parts, finish, usage, model, rid, timings = [], None, None, self.spec.model, None, None
        stream = await self._o.chat.completions.create(**kwargs, stream=True, stream_options={"include_usage": True})
        async for chunk in stream:
            usage = chunk.usage or usage
            rid, model = rid or chunk.id, chunk.model or model
            timings = (chunk.model_extra or {}).get("timings") or timings
            for ch in chunk.choices:
                if ch.delta and ch.delta.content:
                    parts.append(ch.delta.content)
                finish = ch.finish_reason or finish
        if finish is None or usage is None:
            raise TransientError("stream ended before the answer was complete")
        ptd = getattr(usage, "prompt_tokens_details", None)
        cached = (getattr(ptd, "cached_tokens", 0) or 0) if ptd else int((timings or {}).get("cache_n") or 0)
        r = CallResult(text="".join(parts), model=model, input_tokens=(usage.prompt_tokens or 0) - cached,
                       output_tokens=usage.completion_tokens or 0, cache_read_tokens=cached,
                       stop_reason={"length": "max_tokens", "stop": "end_turn"}.get(finish, finish), request_id=rid)
        r.extra = {"provider_cost": None, "provider": None, "reasoning_tokens": 0, "timings": timings}
        return r


async def with_retries(fn, attempts: int = 5, base: float = 2.0):
    for i in range(attempts):
        try:
            return await fn()
        except TransientError:
            if i == attempts - 1:
                raise
            await asyncio.sleep(base * (2**i) + random.uniform(0, 1))


def parse_json_text(text: str) -> dict:
    t = text.strip()
    if t.startswith("```"):
        t = t.split("\n", 1)[1].rsplit("```", 1)[0]
    start, end = t.find("{"), t.rfind("}")
    return json.loads(t[start : end + 1])
