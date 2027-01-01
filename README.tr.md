# OttomanLedger

[English](README.md) · Türkçe

[Parquet veri setini indirin](https://huggingface.co/datasets/mkebiclioglu/ottoman-ledger) · [Veri sözlüğü](docs/data_dictionary.md) · [DuckDB örnekleri](docs/example_queries.sql) · [Yöntem](docs/methodology.md) (bağlantılı belgeler İngilizcedir)

OttomanLedger, yayımlanmış *İstanbul Kadı Sicilleri* transkripsiyonlarını aranabilir bir veri setine dönüştürür. Bir satışın, borcun, şahitliğin veya mahkeme emrinin hangi sicilde, hangi basılı sayfada ve hangi cümlede geçtiğini bulabilirsiniz. Her kayıtta transkripsiyonun yanı sıra günümüz Türkçesine ve İngilizceye makine çevirisi yer alır.

**Bu sürüm, 1513–1911 yıllarına ait 97 sicilden 50.986 kayıt içerir.** PDF’lerin ayrıştırıldığı ilk aşama, yayımlanmış 100 sicilin tamamını ve 54.592 kaydı kapsar. Kalan siciller bu sürümde yer almaz.

> Çeviriler ve olay sınıflandırmaları tarihçiler tarafından doğrulanmamıştır. Bir kaydı kaynak göstermeden önce transkripsiyondaki ilgili bölümü ve basılı yayını kontrol edin. Ayrıca bkz. [bilinen sınırlılıklar](#bilinen-sınırlılıklar) ve [kaynak hakları](NOTICE.md).

## Kayıtları ve olayları ayrı sayın

Bir kayıtta birden fazla olay bulunabilir. Örneğin aynı dava bir iddia, bir şahitlik ve bir mahkeme emri içerebilir. Kayıtları saymak için `source_record_id`, çıkarılan olayları saymak için `event_index > 0`, iddiaları mahkemenin tespitlerinden ayırmak için `event_status` kullanın. `event_index = 0` olan satır, hiç olay çıkarılamamış bir kaydı gösterir.

Yukarıdaki bağlantıdan `ottoman_ledger.parquet` dosyasını indirin ve dosyanın bulunduğu klasörde aşağıdaki sorguyu DuckDB ile çalıştırın. PDF’lere veya API anahtarına ihtiyacınız yoktur.

```sql
SELECT
    volume_id,
    count(DISTINCT source_record_id) AS records,
    count(*) FILTER (WHERE event_index > 0) AS events
FROM read_parquet('ottoman_ledger.parquet')
GROUP BY volume_id
ORDER BY records DESC;
```

Bu sürümde `usk084` için **1.379 kayıt** görmelisiniz. 97 sicilin `records` sütunu toplandığında 50.986 çıkmalıdır. Yalnızca satırları saymak, kayıt sayısını olduğundan yüksek gösterir.

Parasal tutarlar için iç içe yapıdaki `amounts` alanına bakın ve toplama yapmadan önce `amount_kind` değerine göre süzün. Bir toplam ile onu oluşturan kalemler yan yana bulunabilir. İç içe verilerle nasıl çalışılacağını [örnek sorgular](docs/example_queries.sql) gösterir.

<details>
<summary>97 sicilin tamamı: mahkeme, tarih ve kayıt sayısı</summary>

| sicil | mahkeme | yıllar | kayıt |
|---|---|---|---|
| usk001 | Üsküdar | H. 919-927 / M. 1513-1521 | 826 |
| usk002 | Üsküdar | H. 924-927 / M. 1518-1521 | 902 |
| usk005 | Üsküdar | H. 930-936 / M. 1524-1530 | 688 |
| usk009 | Üsküdar | H. 940-942 / M. 1534-1536 | 1072 |
| usk014 | Üsküdar | H. 953-955 / M. 1546-1549 | 657 |
| usk017 | Üsküdar | H. 956-963 / M. 1549-1556 | 873 |
| blt001 | Balat | H. 964-965 / M. 1557-1558 | 572 |
| tph002 | Tophane | H. 966-967 / M. 1558-1559 | 893 |
| bsk002 | Beşiktaş | H. 966-968 / M. 1558-1561 | 644 |
| usk026 | Üsküdar | H. 970-971 / M. 1562-1563 | 1032 |
| blt002 | Balat | H. 970-971 / M. 1563 | 543 |
| glt015 | Galata | H. 981-1000 / M. 1573-1591 | 507 |
| glt005 | Galata | H. 983-984 / M. 1575-1576 | 238 |
| glt007 | Galata | H. 985-986 / M. 1577-1578 | 223 |
| usk051 | Üsküdar | H. 987-988 / M. 1579-1580 | 750 |
| usk056 | Üsküdar | H. 990-991 / M. 1582-1583 | 497 |
| eyp003 | Eyüp | H. 993-995 / M. 1585-1587 | 346 |
| usk084 | Üsküdar | H. 999-1000 / M. 1590-1591 | 1379 |
| ist191 | İstanbul | H. 1000-1027 / M. 1591-1617 | 536 |
| rsm021 | Rumeli Sadâreti | H. 1002-1003 / M. 1594-1595 | 339 |
| glt020 | Galata | H. 1005-1007 / M. 1596-1599 | 577 |
| glt032 | Galata | H. 1015-1016 / M. 1606-1607 | 276 |
| evk001 | Evkâf-ı Hümâyûn | H. 1016-1035 / M. 1608-1626 | 586 |
| has005 | Hasköy | H. 1020-1053 / M. 1612-1643 | 613 |
| glt037 | Galata | H. 1022-1024 / M. 1613-1615 | 207 |
| has003 | Hasköy | H. 1023-1081 / M. 1615-1670 | 314 |
| glt046 | Galata | H. 1024-1029 / M. 1615-1620 | 154 |
| ist003 | İstanbul | H. 1027 / M. 1618 | 781 |
| eyp019 | Eyüp | H. 1028-1030 / M. 1619-1620 | 629 |
| rsm040 | Rumeli Sadâreti | H. 1033-1034 / M. 1623-1624 | 372 |
| evm001 | Evkâf Muhasebesi | H. 1042-1044 / M. 1632-1635 | 282 |
| rsm056 | Rumeli Sadâreti | H. 1042-1043 / M. 1633 | 318 |
| eyp037 | Eyüp | H. 1047 / M. 1637-1638 | 604 |
| glt065 | Galata | H. 1051-1053 / M. 1641-1644 | 312 |
| eyp049 | Eyüp | H. 1054 / M. 1644 | 319 |
| rsm080 | Rumeli Sadâreti | H. 1057-1059 / M. 1647-1649 | 292 |
| bsk063 | Beşiktaş | H. 1061-1062 / M. 1651-1652 | 381 |
| ahi001 | Ahî Çelebi | H. 1063-1064 / M. 1652-1653 | 534 |
| eyp061 | Eyüp | H. 1065-1066 / M. 1655 | 353 |
| rsm106 | Rumeli Sadâreti | H. 1067-1069 / M. 1656-1658 | 870 |
| eyp074 | Eyüp | H. 1072-1073 / M. 1661-1662 | 451 |
| glt090 | Galata | H. 1073-1074 / M. 1663 | 546 |
| eyp082 | Eyüp | H. 1081 / M. 1670-1671 | 233 |
| bab011 | Bâb | H. 1081 / M. 1670-1671 | 625 |
| glt114 | Galata | H. 1083-1085 / M. 1672-1674 | 673 |
| has010 | Hasköy | H. 1085-1090 / M. 1674-1679 | 262 |
| ist018 | İstanbul | H. 1086-1087 / M. 1675-1676 | 689 |
| rsm127 | Rumeli Sadâreti | H. 1090-1091 / M. 1679-1680 | 381 |
| eyp090 | Eyüp | H. 1090-1091 / M. 1679-1680 | 775 |
| bab046 | Bâb | H. 1096-1097 / M. 1685-1686 | 796 |
| ist020 | İstanbul | H. 1099-1100 / M. 1688-1689 | 390 |
| bab054 | Bâb | H. 1102 / M. 1691 | 537 |
| ist022 | İstanbul | H. 1107-1108 / M. 1695-1697 | 561 |
| ksm019 | Kısmet-i Askeriyye | H. 1109-1110 / M. 1698-1699 | 860 |
| rsm161 | Rumeli Sadâreti | H. 1115-1116 / M. 1704 | 575 |
| bab092 | Bâb | H. 1120-1121 / M. 1709 | 644 |
| krt001 | Kartal | H. 1128-1133 / M. 1716-1721 | 491 |
| eyp138 | Eyüp | H. 1129-1131 / M. 1717-1718 | 212 |
| glt259 | Galata | H. 1137-1138 / M. 1724-1725 | 456 |
| ist024 | İstanbul | H. 1138-1151 / M. 1726-1738 | 307 |
| ksm059 | Kısmet-i Askeriyye | H. 1143 / M. 1730-1731 | 431 |
| bab151 | Bâb | H. 1143-1144 / M. 1731 | 461 |
| bab150 | Bâb | H. 1143-1144 / M. 1730-1732 | 829 |
| eyp163 | Eyüp | H. 1147-1149 / M. 1734-1736 | 242 |
| usk396 | Üsküdar | H. 1150-1151 / M. 1737-1738 | 291 |
| bab172 | Bâb | H. 1152-1153 / M. 1740 | 823 |
| usk403 | Üsküdar | H. 1154-1155 / M. 1740-1742 | 422 |
| eyp182 | Eyüp | H. 1154-1161 / M. 1741-1748 | 1066 |
| eyp175 | Eyüp | H. 1157-1159 / M. 1745-1746 | 338 |
| bab197 | Bâb | H. 1162-1163 / M. 1749-1750 | 770 |
| rsm272 | Rumeli Sadâreti | H. 1171-1172 / M. 1758 | 632 |
| ada001 | Adalar | H. 1178-1184 / M. 1764-1771 | 182 |
| ist025 | İstanbul | H. 1179-1180 / M. 1765-1767 | 643 |
| ist033 | İstanbul | H. 1183-1185 / M. 1769-1770 | 266 |
| ist044 | İstanbul | H. 1193-1194 / M. 1779-1780 | 257 |
| dpm001 | Davud Paşa | H. 1196-1197 / M. 1782-1783 | 788 |
| ist056 | İstanbul | H. 1201-1203 / M. 1786-1787 | 295 |
| usk531 | Üsküdar | H. 1204-1207 / M. 1790-1793 | 1645 |
| ist078 | İstanbul | H. 1216-1217 / M. 1801-1803 | 653 |
| ist097 | İstanbul | H. 1217-1225 / M. 1802-1810 | 429 |
| glt580 | Galata | H. 1221-1222 / M. 1806-1808 | 718 |
| ist094 | İstanbul | H. 1222-1223 / M. 1807-1809 | 588 |
| ist137 | İstanbul | H. 1236-1238 / M. 1821-1822 | 471 |
| ist138 | İstanbul | H. 1237-1238 / M. 1821-1822 | 385 |
| ist154 | İstanbul | H. 1237-1246 / M. 1822-1831 | 270 |
| mpm001 | Mahmud Paşa | H. 1240-1242 / M. 1825-1827 | 571 |
| ist147 | İstanbul | H. 1241-1242 / M. 1826 | 141 |
| ist148 | İstanbul | H. 1241-1242 / M. 1826-1827 | 479 |
| ist156 | İstanbul | H. 1246-1247 / M. 1831-1832 | 474 |
| ana001 | Anadolu Sadâreti | H. 1247-1250 / M. 1831-1834 | 185 |
| ana002 | Anadolu Sadâreti | H. 1251-1257 / M. 1835-1841 | 253 |
| bab397 | Bâb | H. 1255-1256 / M. 1839-1840 | 590 |
| ist172 | İstanbul | H. 1257-1258 / M. 1841-1842 | 485 |
| mah003 | Mahfel-i Şer‘iyyât | H. 1273-1274 / M. 1857 | 143 |
| ist211 | İstanbul | H. 1278-1279 / M. 1862-1863 | 250 |
| ist334 | İstanbul | H. 1280-1329 / M. 1863-1911 | 527 |
| evk673 | Evkâf-ı Hümâyûn | H. 1300-1301 / M. 1883-1884 | 238 |

</details>

## Bir satır nasıl okunur?

| Soru | Nereye bakmalı? |
| --- | --- |
| Metin nereden geliyor? | Sicil, mahkeme, varak, basılı sayfa, yayına hazırlayanın koyduğu başlık, tam transkripsiyon ve `supporting_passage`. |
| Ne olmuş? | `event_type` alanını `event_status` ile birlikte okuyun. Bir mahkeme emri, tek başına o emrin yerine getirildiğini göstermez. |
| Ne zaman ve nerede? | Özgün tarih ifadesini, çevrilmiş tarih aralığı ve kesinlik derecesiyle karşılaştırın. Mahkemenin yeri, olayın geçtiği yerden farklı olabilir. |
| Kimler yer almış? | Kişi girdilerinde roller bulunur; din veya hukuki statü gibi nitelikler, kaynakta belirtilmişse dayanağıyla birlikte verilir. |

## Veri seti nasıl hazırlanıyor?

Yazılım, metni PDF’lerden yeniden kurar, kayıt sınırlarını konu diziniyle karşılaştırır ve hicrî tarihleri çözümler. Çevirileri ve yapılandırılmış olayları 74 sicil için Tencent Hy4 Flash, `glt090` için kiralık bir GPU üzerinde çalıştırılan Google Gemma 4 26B-A4B, `ist025`, `bab197`, `ist156`, `ist137`, `bab011`, `ist078`, `ist097`, `eyp090`, `ist018`, `bab046`, `evk001`, `ist022` ve `rsm106` için Claude Opus 5.6, `ist148`, `bab092`, `bab172`, `glt114`, `ist094`, `rsm161`, `ist172`, `bab150` ve `usk531` için Claude Sonnet 5.6 üretir; Claude ile etiketlenen bu 22 sicilde adlar, tutarlar, tarihler ve şahitler kuralla okunur. Her kaydın hangi modelden geldiği `extraction_model` sütununda yazar. Dışa aktarmadan önce Pydantic doğrulaması ve kaynakla karşılaştırma; şema, sayı ve alıntı sorunlarını işaretler.

İlk 36 sicilde Tencent’in kendi uç noktası kullanıldı. Aralık 2026 başında eklenen 30 sicil, OpenRouter aracılığıyla Pearl Research üzerinden, yedek olarak da DeepInfra ile işlendi. 26 Aralık 2026’da eklenen sekiz sicil OpenRouter aracılığıyla Fireworks üzerinden, çıktı JSON şeması ve Latin harfleriyle sınırlandırılarak işlendi. 27 Aralık 2026’dan beri eklenen siciller, kümeler hâlinde Claude tarafından, Claude Code içinde veya Message Batches API üzerinden etiketlendi. Hizmeti hangi sağlayıcının verdiği kaydedilir. Doğruluğu ölçmek için 520 kayıtlık bir insan değerlendirmesi planlanmaktadır.

<details>
<summary>Modüller ve görevleri</summary>

| modül | görevi |
|---|---|
| `pdftext.py` | metni glif düzeyinde yeniden kurma, bitişik harf ve özel karakter düzeltmeleri, döndürülmüş sayfalar, satır türleri |
| `records.py` | başlık tespiti, birden çok sayfaya yayılan kayıtlar, satır sonu tireleri, dizin çözümleme ve karşılaştırma |
| `volumes.py` | iç kapaklardan cilt bilgileri |
| `dates.py` | hicrî tarih ifadelerinin çözümlenmesi ve hesabî takvimle çevrilmesi (yayına hazırlayanların verdiği tarih çiftleriyle sınanmıştır) |
| `schema.py` | çıkarımın Pydantic şeması |
| `extract.py`, `batch.py`, `llm.py` | eşzamansız ve toplu çalıştırma, önbellek, şema onarımı, kullanım kaydı, sağlayıcılar |
| `local.py`, `rules.py` | kuralla okunan bilgiler, denetimler ve birleştirme; kümeler hâlinde etiketlemede (`scripts/label.py`) ve yerel küçük modelle çıkarımda (Ollama) kullanılır |
| `repair.py` | hatalı alanları, çıkarımın tamamını yinelemeden tek tek düzeltme |
| `validate.py` | her çıkarımın kaynağıyla kurala dayalı olarak karşılaştırılması |
| `dedupe.py` | tüm derlemde birbirine çok benzeyen kayıtlar |
| `crossmodel.py` | aynı kayıtlarda modeller arası uyum |
| `geocode.py` | temkinli Wikidata eşleştirmesiyle koordinat bulma; sonuçlar `data/gazetteer.json` içinde saklanır |
| `annotate.py`, `annotation/` | insan eliyle hazırlanan referans kümesi ve puanlama |
| `build.py` | tipli Arrow şeması ve Parquet yazımı |
| `report.py` | veri kalitesi raporu |

</details>

## Bir sicili baştan işleyin

Python 3.11 veya üstünü kullanın ve komutları deponun kök klasöründe çalıştırın. Kaynak PDF’leri [İstanbul Kadı Sicilleri](https://www.kadisicilleri.org/) sitesinden indirip `OTTOMAN_LEDGER_SOURCES` değişkenine bulundukları klasörü yazın. PDF’ler ve yerel önbellekler Git’e dahil değildir.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev,openai]"
export OTTOMAN_LEDGER_SOURCES=/path/to/kadisicilleri
ottoman-ledger corpus
ottoman-ledger dedupe
ottoman-ledger sample
pytest
```

Sonraki aşama metni bir model sağlayıcısına gönderir ve ücretli olabilir. Önce `OPENROUTER_API_KEY` ortam değişkenini tanımlayın ve [pipeline.toml](config/pipeline.toml) dosyasını gözden geçirin. Aşağıdaki örnek, `ist147` sicilindeki 141 kaydı işler.

```bash
ottoman-ledger extract --model hy4-flash --sample volume:ist147
python scripts/repair_schema.py ist147
python scripts/curate_auto.py ist147
python scripts/curate_generic.py ist147
python scripts/curate_persons.py ist147
python scripts/curate_quotes.py ist147
python scripts/curate_years.py ist147
python scripts/curate_glosses.py ist147
python scripts/curate_formulas.py ist147
python scripts/redo_translations.py ist147
ottoman-ledger geocode --model hy4-flash --sample volume:ist147
ottoman-ledger build --model hy4-flash --sample volume:ist147 --out work/out/ist147.parquet
```

Çıktıyı denetlemek için yukarıdaki sorguyu `work/out/ist147.parquet` ile çalıştırın. Birden fazla sicil için her aşamada aynı virgülle ayrılmış seçimi kullanın; örneğin `--sample volume:usk001,usk002`. Yayımlanan sürümde elle yapılmış düzeltmeler ve bazı kayıtların yeniden çevirileri de bulunduğundan, modelden alacağınız yeni çıktı farklı olabilir. Bkz. [terim sözlüğü](data/terminology.yaml) ve [yöntem](docs/methodology.md).

### API anahtarı olmadan: kendi bilgisayarınızda küçük bir model

Bir sicil, ekran kartı olmayan bir dizüstü bilgisayarda [Ollama](https://ollama.com/) ile de işlenebilir. Tarihleri, şahitleri, tutarları ve adların çoğunu kurallar okur; model, yayımlanmış benzer bir kaydı örnek alarak çeviriyi yapar ve olayları sıralar. Denetimler, kusurlu çevirileri bir kez geri gönderir. 16 GB bellekli 2018 model bir dizüstünde kayıt başına yaklaşık beş dakika sürer. İşlemi durdurup sonra sürdürebilirsiniz. `--append-to` sicili yayımlanmış dosyaya ekler; öteki sicillerin çıkarım dosyaları gerekmez. Denememizde denetimler, uzun belgelerdeki ciddi hataları kaçırdı; bu yüzden çıktıyı kaynakla karşılaştırarak okuyun. Yayımlanan hiçbir sicil bu yolla hazırlanmamıştır. Windows’ta önce `PYTHONUTF8=1` ayarlayın. Ayrıntılar için bkz. [yöntem](docs/methodology.md).

```bash
ollama pull gemma4:e4b
ottoman-ledger extract-local --sample volume:ist012 --released ottoman_ledger.parquet
ottoman-ledger geocode --model gemma4-e4b-local --sample volume:ist012
ottoman-ledger build --model gemma4-e4b-local --sample volume:ist012 --append-to ottoman_ledger.parquet --out work/out/ottoman_ledger.parquet
```

## Lisans ve kaynak gösterme

Kod MIT lisanslıdır. Transkripsiyonların hakları İSAM’a (2008-2012 dizisi) ve İstanbul Kültür ve Sanat Ürünleri A.Ş.’ye (2019 dizisi) aittir. Bkz. [NOTICE.md](NOTICE.md). Transkripsiyonlar, ticari olmayan araştırma ve öğretim amacıyla, kaynağı eksiksiz gösterilerek veri setine alınmıştır; hak sahipleri isterse kaldırılacaktır.

## Bilinen sınırlılıklar

- Örneklem: Yayımlanan siciller bir seçkidir (ilk dizide her mahkemeden kabaca on yılda bir sicil; ikinci dizide ağırlık suriçi mahkemelerindedir). Osmanlı İstanbul’unun, hele imparatorluğun tamamının rastgele bir örneklemi değildir.
- Transkripsiyon: Yayına hazırlayanlar imlayı birörnekleştirmiş, gayrimüslim adlarının farklı yazılışlarını birleştirmiş ve şüpheli okumaları işaretlemiştir. Basılı transkripsiyondaki hatalar veri setine de geçer.
- Çeviri ve çıkarım makine ürünüdür (Hy4 Flash; `glt090` için Gemma 4 26B-A4B; `ist025`, `bab197`, `ist156`, `ist137`, `bab011`, `ist078`, `ist097`, `eyp090`, `ist018`, `bab046`, `evk001`, `ist022` ve `rsm106` için Claude Opus 5.6; `ist148`, `bab092`, `bab172`, `glt114`, `ist094`, `rsm161`, `ist172`, `bab150` ve `usk531` için Claude Sonnet 5.6). Otomatik denetimler sorunların yerini gösterir, doğruluğu ölçmez. Yaklaşık 370 olayın `supporting_passage` alanındaki alıntı kaynakta birebir bulunamamıştır. 14 kayıtta ise hiç olay yoktur (metni olmayan başlıklar, okunamayan sayfalar, eksik parçalar ve modelin defalarca işleyemediği birkaç belge).
- Claude Opus 5.6 ve Claude Sonnet 5.6 ile etiketlenen siciller (bkz. `extraction_model`) ötekilerden daha az ayrıntı içerir: `assets`, akrabalık ilişkileri, ödeyen ve alacaklı bilgisi yoktur. Kuralların tanıyamadığı kişiler `participants` alanında eksik olabilir; bu kişileri çevirilerde arayın.
- Koordinatlar, insan denetiminden geçmemiş otomatik Wikidata eşleştirmelerinden gelen bugünkü merkez noktalarıdır; mahallelerin tarihî sınırları farklıdır. Başka bir şehrin mahallesi, İstanbul’daki adaşının yerinde görünebilir; kaydın metniyle karşılaştırın. Başka bir kasabanın mahallesi yine de İstanbul’daki adaşının yerinde görünebilir; kaydın metniyle karşılaştırın.
- Tarihler hesabî takvimle çevrilir; ayların gerçek başlangıcı iki güne kadar farklı olabilir.
