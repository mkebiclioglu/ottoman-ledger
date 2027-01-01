"""Turkish version of the Hugging Face dataset card (README.tr.md on the Hub). Keep in step with `hfcard.CARD`."""

CARD_TR = """# OttomanLedger: Yapılandırılmış veri olarak İstanbul Kadı Sicilleri

[English](README.md) · Türkçe

Yayımlanmış *İstanbul Kadı Sicilleri* transkripsiyonlarından (100 cilt, 16.-19. yüzyıl) elde edilen, olay
düzeyinde ve makinece okunabilir veri. Her satır, kaynağa dayanan tek bir olaydır; bir mahkeme kaydının bütün
satırları aynı `source_record_id` değerini taşır. Her satırda ayrıca transkripsiyonun tamamı, günümüz Türkçesine
ve İngilizceye makine çevirisi ve veri kalitesi alanları bulunur.

> **Durum: 100 sicilden {n_volumes} tanesi yayımlandı.** Çeviriler ve çıkarımlar makine ürünüdür, tarihçiler tarafından
> doğrulanmamıştır. `validation_status` ve `validation_issues` alanlarından ve aşağıdaki değerlendirme sonuçlarından
> yararlanın; `model_confidence` değerini doğruluk ölçüsü saymayın.

## Sürüm notları

{release}

## Kapsam

{coverage}

## Hızlı başlangıç

```python
import duckdb
duckdb.sql("SELECT primary_category, event_status, count(*) FROM 'hf://datasets/{repo}/ottoman_ledger.parquet' GROUP BY ALL ORDER BY 3 DESC")

from datasets import load_dataset
ds = load_dataset("{repo}", split="train")

import polars as pl
df = pl.read_parquet("hf://datasets/{repo}/ottoman_ledger.parquet")
```

Kayıtları `count(distinct source_record_id)` ile sayın. Parasal tutarlar ait oldukları olayın içinde yer alır (`amounts`);
bu nedenle `unnest(amounts)` üzerinden toplama yapmak aynı girdiyi iki kez saymaz. Toplamların kalem değerlerine
eklenmemesi için `amount_kind` alanına göre süzün. Diğer sorgular: [example_queries.sql](example_queries.sql).

Günümüz Türkçesine çeviri `translation_tr`, olayların Türkçe açıklaması `event_description_tr` sütunundadır. Sütun adları ve
kategori değerleri İngilizcedir.

## Yapı

Bütün sütunlar için bkz. [data_dictionary.md](data_dictionary.md) (İngilizce). Ana gruplar: kaynak bilgisi (mahkeme, sicil, varak, basılı
sayfa, yayına hazırlayanın başlığı, yazma referansı); zaman (metindeki tarih ifadesi, hicrî bileşenler, Gregoryen ve
Jülyen aralıklar, kesinlik, belirsizlik, tescil ve olay tarihleri); coğrafya (tarihî adlar, metinde geçtiği biçimiyle
idari bağlılık, eşleştirilebildiyse bugünkü ad ve koordinatlar); olay (kategori, tür, bilgi durumu, delil türü,
açıklamalar); kişiler (iç içe; cinsiyet, din ve hukuki statü yalnızca metinde açıkça geçiyorsa, dayanağıyla birlikte);
tutarlar ve mallar (iç içe); metin (transkripsiyon ve çeviriler); kalite (model, istem sürümü, doğrulama durumu ve
sorunları, belirsizlik işaretleri, eksik bilgiler).

### Bilgi durumu

`event_status`; tamamlanmış işlemleri, ikrarları, iddiaları, inkârları, şahitlikleri, hukuki beyanları, mahkeme
tespitlerini, mahkeme emirlerini, padişah emirlerini ve resmî emirleri, dilekçeleri, keşif ve incelemeleri, sulhları, atamaları,
tescilleri, sonradan düşülen notları ve anlatılan geçmiş olayları birbirinden ayırır. İddia hiçbir zaman olgu sayılmaz; bir
emir de yerine getirildiğinin kanıtı değildir.

### Tarihler

Hicrî ifadeler kurala dayalı olarak çözümlenir ve hesabî hicrî takvimle çevrilir (civil epoch; TTK / Unat cetvelleriyle
eşdeğer). Kesinlik derecesi açıkça belirtilir (gün, ayın on günlük dilimi, ay, yıl); daha kaba tarihler aralık olarak
verilir. Günü belli tarihlerde, hilalin görülmesinden kaynaklanan +/-2 günlük belirsizlik vardır. `western_civil_*`
sütunları, yayına hazırlayanların yaptığı gibi, 15 Ekim 1582’den önce Jülyen, sonra Gregoryen takvimi kullanır.

## Değerlendirme

{evaluation}

## Bilinen sınırlılıklar ve yanlılıklar

- **Seçim**: Yayımlanan siciller bir seçkidir (ilk dizide her mahkemeden yaklaşık on yılda bir sicil; ikinci dizide
  ağırlık suriçi mahkemelerinde ve Çarşamba/Cuma divanlarındadır). Veri İstanbul merkezli ve kentlidir; mahkemeye
  başvuran kişilerden yana yanlıdır.
- **Transkripsiyon**: Yayına hazırlayanlar imlayı ve gayrimüslim adlarını birörnekleştirmiştir; şüpheli okumalar (`?`) ve okunamayan
  yerler (`(…)`) vardır. Tıpkıbasımlar dahil değildir.
- **Çeviri**: Kalıplaşmış Osmanlı hukuk dilinin makine çevirisidir. Bugün karşılığı olmayan terimler açıklamasıyla
  korunur. Arapça kayıtlar yalnızca yayına hazırlayanların Türkçe metni üzerinden bilinir.
- **Çıkarım**: Modelin atladığı ve yanlış sınıflandırdığı yerler vardır; bkz. `validation_issues`. Yaklaşık 370 olayın
  `supporting_passage` alanındaki alıntı kaynakta birebir bulunamamıştır. 14 kayıtta hiç olay yoktur (metni olmayan başlıklar, okunamayan sayfalar,
  eksik parçalar ve modelin defalarca işleyemediği birkaç belge).
- **`extraction_model` değeri `claude-opus-5-6` veya `claude-sonnet-5-6` olan sicillerde daha az ayrıntı**: `assets`, ilişkiler, ödeyen ve alacaklı bilgisi yoktur; kuralların tanıyamadığı
  kişiler `participants` alanında eksik olabilir.
- **Coğrafya**: Koordinatlar, insan denetiminden geçmemiş otomatik Wikidata eşleştirmelerinden gelen bugünkü merkez noktalarıdır.
- **İddia ve olgu**: Bir olayı gerçekleşmiş saymadan önce `event_status` alanına göre süzün.

## Kaynak

Transkripsiyonlar: *İstanbul Kadı Sicilleri*, İSAM (2008-2012) ve Kültür AŞ / İstanbul Medipol Üniversitesi (2019),
proje yöneticisi M. Âkif Aydın, editör Coşkun Yılmaz. Asılları İstanbul Müftülüğü Şer‘iyye Sicilleri Arşivi’ndedir.
Çevrimiçi: kadisicilleri.org. Kod: https://github.com/mkebiclioglu/ottoman-ledger (MIT).

## Lisans ve haklar

`source_transcription` sütunu, yayına hazırlayanların Latin harfli transkripsiyonunu aynen içerir; © İSAM (2008-2012 dizisi) ve
İstanbul Kültür ve Sanat Ürünleri A.Ş. (2019 dizisi). Ticari olmayan araştırma ve öğretim amacıyla, kaynağı eksiksiz
gösterilerek eklenmiştir. İtirazı olan hak sahipleri bu sayfada bir tartışma (Discussions) açabilir; metin kaldırılacaktır. Çeviriler,
yapılandırılmış alanlar ve kod veri setini hazırlayan tarafından yayımlanmıştır; Wikidata kaynaklı koordinatlar CC0’dır.
"""
