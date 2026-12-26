"""Pydantic models: what the LLM must return for one court record, and validation helpers.

Design rules enforced here (and in validate.py):
* every event, person, amount and date carries a verbatim `evidence` quote from the source;
* `status` separates completed acts from allegations, testimony, declarations, findings,
  court orders, imperial orders, petitions and later notes;
* gender / religion / legal status are only recorded when explicitly stated, with evidence;
* amounts belong to exactly one event, so totals are never double counted.
"""

from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

PROMPT_SCHEMA_VERSION = "2026-11-29.2"


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Category(str, Enum):
    real_estate = "real_estate"
    finance_credit_debt = "finance_credit_debt"
    commerce_trade = "commerce_trade"
    inheritance_wealth = "inheritance_wealth"
    marriage_family = "marriage_family"
    employment_occupation = "employment_occupation"
    criminal_justice = "criminal_justice"
    civil_justice = "civil_justice"
    government_administration = "government_administration"
    taxation = "taxation"
    religious_charitable = "religious_charitable"
    slavery_manumission = "slavery_manumission"
    infrastructure_construction = "infrastructure_construction"
    agriculture_livestock = "agriculture_livestock"
    demographics_migration = "demographics_migration"
    health_medicine = "health_medicine"
    prices_wages_currency = "prices_wages_currency"
    military = "military"
    public_order_security = "public_order_security"
    guilds_crafts = "guilds_crafts"
    religious_conversion = "religious_conversion"
    other = "other"


class EventStatus(str, Enum):
    completed_transaction = "completed_transaction"  # sale, lease, payment, marriage concluded
    acknowledgement = "acknowledgement"  # ikrâr: a party's own binding declaration
    allegation = "allegation"  # da‘vâ / complaint / accusation, not proven
    denial = "denial"
    testimony = "testimony"  # witness statements on the facts
    legal_declaration = "legal_declaration"  # appointment of agent, release, bequest, waqf deed
    judicial_finding = "judicial_finding"  # the court establishes a fact (sübût) or verdict
    court_order = "court_order"  # tenbîh / hükm: instruction; does NOT prove compliance
    imperial_or_official_order = "imperial_or_official_order"  # ferman, buyruldu
    petition = "petition"
    inspection_report = "inspection_report"  # keşf
    settlement = "settlement"  # sulh
    appointment = "appointment"
    registration = "registration"  # list/price/inventory registered as such
    subsequent_event = "subsequent_event"  # later annotation about what happened after
    planned_or_conditional = "planned_or_conditional"
    reported_past_event = "reported_past_event"  # background narrated by a party
    other = "other"


class EvidenceType(str, Enum):
    acknowledgement_ikrar = "acknowledgement_ikrar"
    witness_testimony_beyyine = "witness_testimony_beyyine"
    oath_yemin = "oath_yemin"
    refusal_of_oath_nukul = "refusal_of_oath_nukul"
    documentary = "documentary"  # hüccet, temessük, berat, ferman shown in court
    inspection_kesf = "inspection_kesf"
    official_report = "official_report"
    notoriety_or_common_knowledge = "notoriety_or_common_knowledge"
    none_stated = "none_stated"
    not_applicable = "not_applicable"


class DateType(str, Enum):
    registration = "registration"  # date the record was written in the register
    document_issued = "document_issued"  # date of a copied order/deed
    event = "event"  # date of an event narrated inside the record
    term_start = "term_start"
    term_end = "term_end"
    death = "death"
    payment_due = "payment_due"
    other = "other"


class DateMention(Strict):
    date_id: str = Field(description="d1, d2, ...")
    expression: str = Field(description="verbatim date passage copied exactly from the source")
    date_type: DateType
    refers_to_event_ids: list[str] = Field(default_factory=list)
    calendar: Literal["hijri", "rumi_or_solar_month", "regnal_or_other", "unclear"]
    hijri_year: int | None = Field(default=None, description="only if stated in the text; never computed from the volume")
    hijri_month: int | None = None
    hijri_day: int | None = None
    note: str | None = None


class Place(Strict):
    place_id: str = Field(description="p1, p2, ...")
    name_original: str = Field(description="as written in the transcription")
    place_type: Literal["mahalle", "village", "town", "kaza", "nahiye", "sancak", "province", "city", "region",
                        "country", "building", "market", "waterway", "landmark", "other"]
    parent_place_id: str | None = Field(default=None, description="administrative parent given in the text (e.g. village -> kaza)")
    modern_name: str | None = Field(default=None, description="modern name only if the identification is unambiguous; else null")
    modern_country: str | None = None
    evidence: str


class Relation(Strict):
    relation: str = Field(description="e.g. father, mother, son, daughter, husband, wife, brother, sister, heir, "
                                      "guardian_of, ward_of, slave_of, freed_slave_of, agent_of, surety_for, partner_of, "
                                      "son_in_law, employer_of, tenant_of")
    target_person_id: str | None = None
    target_name: str | None = Field(default=None, description="when the relative is named but not a separate participant")
    evidence: str


class Person(Strict):
    person_id: str = Field(description="h1, h2, ...")
    name_original: str = Field(description="full name as written, including patronymic, e.g. 'Pehlivan Mustafa b. Ömer'")
    name_normalized: str = Field(description="modern Turkish spelling, no diacritics beyond Turkish alphabet")
    given_name: str | None = None
    patronym: str | None = None
    titles: list[str] = Field(default_factory=list, description="as written: Ağa, Efendi, Beşe, Çelebi, es-Seyyid, el-Hâc, Hâtun ...")
    occupations: list[str] = Field(default_factory=list, description="occupation words as written (Kassâb, Nalband, imam ...)")
    occupations_en: list[str] = Field(default_factory=list)
    gender_explicit: Literal["male", "female"] | None = Field(default=None, 
        description="ONLY if grammatically or lexically explicit (bt., hâtun, zevce, zimmiye, b. for son) - cite evidence")
    gender_evidence: str | None = None
    religion_or_status_explicit: list[str] = Field(default_factory=list, 
        description="ONLY explicit markers: muslim, zimmi, christian, jewish, armenian, greek_orthodox, catholic, "
                    "foreign_mustemen, convert, slave, freed_slave, askeri, reaya, seyyid, minor, deceased, gypsy_kibti")
    status_evidence: str | None = None
    origin_explicit: str | None = Field(default=None, description="explicit origin e.g. 'Rûsiyyü’l-asl', 'Hekimhanlı', 'Arnavud'")
    residence_place_id: str | None = None
    relations: list[Relation] = Field(default_factory=list)
    is_court_official: bool = Field(default=False, description="kadı, naib, scribe, muhzır acting in their office")
    evidence: str


class Amount(Strict):
    value: float = Field(description="numeric value as stated; convert number words to digits")
    value_text: str = Field(description="verbatim amount passage")
    currency_original: str | None = Field(default=None, description="as written: akçe, guruş, esedî guruş, filori, sultânî, para...")
    currency_normalized: Literal["akce", "kurus", "para", "gold_coin", "foreign_silver_coin", "dinar", "dirhem_money",
                                 "kese", "yuk", "other", "none"]
    amount_kind: Literal["price", "item_value", "total", "subtotal", "deduction", "remainder", "share", "debt",
                         "loan_principal", "interest_or_profit", "rent", "wage", "fee", "tax", "fine", "dower",
                         "maintenance", "settlement", "bail", "waqf_capital", "waqf_income", "expense", "unit_price",
                         "other"]
    payment_purpose: str | None = None
    payment_frequency: Literal["one_time", "daily", "monthly", "yearly", "per_unit", "installments", "unknown"] = "unknown"
    payment_status: Literal["paid", "unpaid", "partially_paid", "claimed", "promised", "ordered", "not_stated"] = "not_stated"
    payer_person_id: str | None = None
    payee_person_id: str | None = None
    equivalent_to_index: int | None = Field(default=None, description="index (0-based, within this event) of another amount stated "
                                                         "as its equivalent, e.g. akçe sum = guruş sum")
    evidence: str


class Asset(Strict):
    asset_type: Literal["house", "room", "shop", "land_plot", "field", "vineyard", "garden_orchard", "farm",
                        "building_other", "share_of_property", "livestock", "slave", "textile_clothing",
                        "household_goods", "jewelry_precious", "weapon", "food_grain", "commodity", "book",
                        "tool", "ship_boat", "cash", "license_gedik", "revenue_right", "other"]
    description: str = Field(description="English description")
    description_original: str
    quantity: float | None = None
    unit_original: str | None = Field(default=None, description="as written: çubuk, zirâ‘, okka, kile, dönüm, bâb, re’s, aded ...")
    property_characteristics: list[str] = Field(default_factory=list, description="e.g. 'two upper rooms', 'with well', 'bounded by road'")
    ownership_status: Literal["mulk_freehold", "waqf", "miri_state", "tasarruf_usufruct", "leased", "pledged",
                              "shared", "unknown"] = "unknown"
    owner_person_id: str | None = None
    location_place_id: str | None = None
    value_amount_index: int | None = Field(default=None, description="index of the amount in this event that values this asset")
    evidence: str


class Participant(Strict):
    person_id: str
    role: str = Field(description="event role, e.g. seller, buyer, claimant, defendant, witness_to_facts, deceased, "
                                  "heir, lender, borrower, lessor, lessee, appointee, official, slave, owner, bride, "
                                  "groom, guardian, surety, agent, accused, victim, petitioner, recipient")


class Attribute(Strict):
    key: str
    value: str


class Event(Strict):
    event_id: str = Field(description="e1, e2, ...")
    category: Category
    secondary_categories: list[Category] = Field(default_factory=list)
    subcategory: str = Field(description="free-text, snake_case, e.g. house_sale, cash_waqf_loan, estate_division")
    event_type: str = Field(description="snake_case act, e.g. sale, lease, debt_acknowledgement, murder_accusation")
    status: EventStatus
    evidence_type: EvidenceType
    description_en: str = Field(description="one or two sentences, faithful, no speculation")
    description_tr: str = Field(description="aynı açıklama modern Türkçe")
    participants: list[Participant] = Field(default_factory=list)
    place_ids: list[str] = Field(default_factory=list)
    date_ids: list[str] = Field(default_factory=list)
    amounts: list[Amount] = Field(default_factory=list)
    assets: list[Asset] = Field(default_factory=list)
    attributes: list[Attribute] = Field(default_factory=list, description="event-specific facts not covered above")
    depends_on_event_id: str | None = Field(default=None, description="e.g. a judicial finding that rests on an allegation")
    evidence: str = Field(description="verbatim quote (<= 400 chars) from the source supporting the event")
    ambiguity_flags: list[str] = Field(default_factory=list)
    model_confidence: float = Field(ge=0, le=1, description="your own confidence; NOT an accuracy measure")


class RecordExtraction(Strict):
    document_type: Literal["hüccet", "i‘lâm", "ferman_or_hüküm", "buyruldu", "tereke_inventory", "narh_price_list",
                           "vakfiye", "arzuhal_petition", "tezkire", "temessük", "register_note", "list_or_account",
                           "appointment_berat", "fetva", "incomplete", "other"]
    source_language: Literal["ottoman_turkish", "arabic_translated_by_editors", "mixed", "other"]
    translation_tr: str = Field(description="complete modern Turkish translation of the whole record")
    translation_en: str = Field(description="complete English translation of the whole record")
    summary_en: str
    persons: list[Person] = Field(default_factory=list, description="all persons except those who appear ONLY in the şuhûdü’l-hâl attestation list")
    instrumental_witnesses: list[str] = Field(default_factory=list, description="names exactly as listed after şuhûdü’l-hâl / şuhûd, in order")
    places: list[Place] = Field(default_factory=list)
    dates: list[DateMention] = Field(default_factory=list)
    events: list[Event] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list, description="e.g. 'date torn', 'price not stated', 'record incomplete'")
    record_ambiguity_flags: list[str] = Field(default_factory=list)


_UNSUPPORTED = {"minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum", "minLength", "maxLength", "maxItems",
                "default", "title"}


def api_json_schema() -> dict:
    """RecordExtraction schema with keywords the structured-output grammar does not accept removed.
    Range constraints are enforced afterwards by Pydantic validation."""

    def clean(node):
        if isinstance(node, dict):
            return {k: clean(v) for k, v in node.items() if k not in _UNSUPPORTED or isinstance(v, dict) and k == "properties"}
        if isinstance(node, list):
            return [clean(x) for x in node]
        return node

    return clean(RecordExtraction.model_json_schema())


# Letters, combining marks, punctuation and currency signs of Latin-script text. No raw quote, backslash or control
# character: grammar engines paste the pattern into a JSON string as is.
LATIN_TEXT = "^[ !#-\\[\\]-~\u00a0-\u024f\u02b0-\u036f\u1e00-\u1eff\u2000-\u2027\u202f-\u205e\u20a0-\u20bf\u2212\u2217]*$"


def latin_only(schema: dict) -> dict:
    """The same schema with every free string limited to Latin script, for servers that constrain decoding to the
    schema (vLLM): the model can then produce neither invalid JSON nor stray CJK, Cyrillic or Arabic words."""

    def walk(node):
        if isinstance(node, list):
            return [walk(x) for x in node]
        if isinstance(node, dict):
            node = {k: walk(v) for k, v in node.items()}
            if node.get("type") == "string" and "enum" not in node and "const" not in node:
                node["pattern"] = LATIN_TEXT
        return node

    return walk(schema)


MAX_ACTS = 14


def facts_schema(schema: dict) -> dict:
    """First of two calls for small models: everything except `events`, ending with `acts_in_order`, a list of every
    act and statement of the record. (In a single call such models list the acts correctly, then stop after one event.)"""
    props = {k: v for k, v in schema["properties"].items() if k != "events"}
    props["acts_in_order"] = {"type": "array", "items": {"type": "string"}, "minItems": 1, "maxItems": MAX_ACTS}
    return {**schema, "properties": props, "required": [k for k in schema["required"] if k != "events"] + ["acts_in_order"]}


def events_schema(schema: dict, n: int) -> dict:
    """Second call: exactly n events, one per listed act."""
    return {"$defs": schema["$defs"], "type": "object", "additionalProperties": False, "required": ["events"],
            "properties": {"events": {"type": "array", "items": {"$ref": "#/$defs/Event"}, "minItems": n, "maxItems": n}}}


TRANSLATION_SCHEMA = {"type": "object", "properties": {"tr": {"type": "string"}, "en": {"type": "string"}},
                      "required": ["tr", "en"], "additionalProperties": False}
