"""Hand corrections of records extracted with Gemma 4 26B-A4B, each checked against the transcription.
Applied and logged ('curation: ...') by curate_gemma.py. References are to ids as they stand after its automatic steps."""

# (record, wrong text, right text, reason): replaced in every string of the extraction
TEXT = [
    ("glt090-00056", "1000 akçe", "1,100 akçe", "'bin yüz akçe' = 1,100"),
    ("glt090-00056", "one thousand akçe", "one thousand one hundred akçe", "'bin yüz akçe' = 1,100"),
    ("glt090-00056", "bin akçe", "bin yüz akçe", "'bin yüz akçe' = 1,100"),
    ("glt090-00304", "1,027,000", "127,000", "'bir yük yirmi yedi bin' = 127,000 (yük = 100,000)"),
    ("glt090-00343", "1200 akçe", "1,000 akçe", "'çil bin akçe' = 1,000 new (bright) akçe"),
    ("glt090-00343", "one thousand two hundred akçe", "one thousand akçe", "'çil bin akçe' = 1,000 new (bright) akçe"),
    ("glt090-00365", "yedi yüz yetmiş akçe", "yedi yüz yetmiş beş akçe", "word missing from the quote"),
    ("glt090-00130", "altı bin dört yüz akçesini", "altı bin dört yüz akçe", "quote"),
    ("glt090-00268", "üç aded bez çarşafı", "yüzer akçe kıymetli üç aded bez çarşaf", "quote"),
    ("glt090-00111", "Zabata", "Zabeta", "name as in the source"),
    ("glt090-00162", "Arnavutköyü", "Arnavudköyü", "name as in the source"),
    ("glt090-00195", "and others from the butchers", "and others present", "'mine’l-huzzâr'"),
    ("glt090-00047", "Cemâziyelâhir in the year", "Cemâziyelevvel in the year", "'Cumâdelûlâ' is the fifth month"),
    ("glt090-00047", "Cemâdelâhir", "Cemâziyelevvel", "'Cumâdelûlâ' is the fifth month"),
    ("glt090-00171", "ayının yetmiş bir bin yetmiş üç yılındaki", "ayının, bin yetmiş üç yılının", "date"),
    ("glt090-00372", "Zilka‘det, 1173", "Zilka‘det, 1073", "date"),
    ("glt090-00372", "Zilka‘det 1173", "Zilka‘det 1073", "date"),
    ("glt090-00427", "bin yetmiş bir senesi Zilhicce", "bin yetmiş üç senesi Zilhicce", "date"),
    ("glt090-00527", "in the year 1170", "in the year 1070", "'bin yetmiş târihi' = 1070"),
    ("glt090-00527", "1170 tarihinde", "1070 tarihinde", "'bin yetmiş târihi' = 1070"),
    ("glt090-00135", "Burgaz", "Burgos", "name as in the source: a village of the Marmara nahiye, not Burgazada"),
    ("glt090-00098", "Patrik", "[patrik]", "mentioned without a name"),
    ("glt090-00241", "(unnamed)", "[Petroya'nın kızı]", "name left blank in the register"),
    ("glt090-00356", "on altı bin akçe", "on altı [50b] bin akçe", "the page turns inside the sum"),
    ("glt090-00328", "selâse ve seb‘în ve elf. Zilka‘deti’ş-şerîfe", "Hurrire fi’l-yevmi’s-sâdis min Zilka‘deti’ş-şerîfe li sene selâse ve seb‘în ve elf", "date quote"),
    ("glt090-00438", "On the eighth day of the eighteenth [sic - text says 'sâmin aşer' which is 18th] of the month", "On the eighteenth day of the month", "date"),
    ("glt090-00523", "bir yük 96400", "196400", "'bir yük doksan altı bin dört yüz' = 196,400 (yük = 100,000)"),
    ("glt090-00523", "one load (yük) 96400", "196400", "'bir yük doksan altı bin dört yüz' = 196,400 (yük = 100,000)"),
    ("glt090-00523", "totaling 96,400", "totaling 196,400", "'bir yük doksan altı bin dört yüz' = 196,400 (yük = 100,000)"),
    ("glt090-00523", "components as 96,400", "components as 196,400", "'bir yük doksan altı bin dört yüz' = 196,400 (yük = 100,000)"),
    ("glt090-00523", " 96.400", " 196.400", "'bir yük doksan altı bin dört yüz' = 196,400 (yük = 100,000)"),
    ("glt090-00181", "Azapkapısı", "Azabkapısı", "name as in the source"),
]

# (record, event, amount index, fields)
AMOUNTS = [
    ("glt090-00056", "e1", 0, {"value": 1100.0}),
    ("glt090-00304", "e2", 0, {"value": 127000.0}),
    ("glt090-00304", "e6", 0, {"value": 127000.0}),
    ("glt090-00523", "e6", 0, {"value": 196400.0}),
    ("glt090-00343", "e4", 0, {"value": 1000.0, "value_text": "çil bin akçe"}),
]

# (record, event, verbatim text of the amount, reason): not a sum of money
DROP_AMOUNTS = [
    ("glt090-00384", "e8", "bir akçe ve bir habbe", "idiom for 'nothing at all'"),
    ("glt090-00458", "e3", "bir akçe", "idiom for 'nothing at all'"),
    ("glt090-00458", "e3", "bir habbe", "idiom for 'nothing at all'"),
    ("glt090-00523", "e2", "", "no sum is stated"),
    ("glt090-00517", "e1", "yirmi seneden beri üzerlerine edâsı lâzım gelen rüsûm-ı ra‘iyyetini", "no sum is stated"),
]

# (record, event, exact passage of the source)
EVIDENCE = [
    ("glt090-00018", "e3", "iki yüz akçe mehr-i müeccelinden ve nafaka-i iddet ve me’ûnet-i süknâsından fâriğa olmak üzre benim ile muhâla‘a-i sahîha-i şer‘iyye ile hul‘ oldukda"),
    ("glt090-00090", "e2", "mülk menzilim mütevellî-i merkūm el-Hâc Ahmed’e dört yüz esedî guruşa bi tarîki’l-istiğlâl bey‘ ve teslîm"),
    ("glt090-00243", "e2", "mezbûrenin zâtını ma‘rifet-i şer‘iyye ile ârifân olan Mustafa Çelebi b. Mehmed ve Mehmed Çelebi b. Abdurrahman nâm kimesne şehâdetleri ile"),
    ("glt090-00257", "e2", "kıbel-i şer‘den mansûb vasîsi ve mezbûrât Sultan ve Kamer ve Âişe nâm hâtunlar taraflarından husûs-ı âti’z-zikre vekîl olup vekâleti ve vesâyeti hasm-ı şer‘-i câhid mahzarında nakl-i şer‘î ile sâbite olan Mustafa b. Abdi"),
    ("glt090-00260", "e4", "mezbûr Mehmed Kapudân zikr olunan kalyonu tahlîs etmese harbî keferesi ahz etmesi mukarrer idi deyû her biri alâ tarîki’ş-şehâde haber vermeğin"),
    ("glt090-00261", "e7", "müşârün-ileyh efendi ol mahalde ketb ve tahrîr"),
    ("glt090-00314", "e7", "müdde‘î-i mezbûr bilâbeyyine bî-vech ta‘arruzdan men‘ birle"),
    ("glt090-00327", "e3", "navl-ı sefîneden hâsıl olup ba‘de külli hesâb hisseme isâbet eden meblağı"),
    ("glt090-00338", "e7", "bâkī kalan meblağı ahz ve cezîre-i Midilli’de Molova kazâsına tâbi‘ İskamya nâm karyede sâkine li ebeveyn er karındaşım kızı ve vârisem olan Havva’ya irsâl ve îsâl eyleye"),
    ("glt090-00463", "e5", "müdde‘î-i mezbûrun mahall-i mezbûra vaz‘ eylediği demirini hafiyyeten ahz eylemediklerine yemîn teklîf olundukda"),
    ("glt090-00346", "e7", "vakf-ı mezkûrun sıhhat ve lüzûmuna hükm etmeğin, min ba‘d vakf-ı mezbûr sahîh ve lâzım olup ve ta‘tîli adîmü’l-ihtimâl oldu"),
    ("glt090-00498", "e8", "meblağ-ı bâkī yetmiş dokuz bin sekiz yüz akçeyi müdde‘î-i mezbûr Resul Efendi’ye edâ ve teslîme vekîl-i mezbûr el-Hâc Halil’e tenbîh birle"),
    ("glt090-00497", "e1", "her keyli altmışar akçeye olmak üzre yedimden müşterâ ve makbûz yüz keyl buğday bahâsından"),
]

# (record, persons, reason)
DROP_PERSONS = [
    ("glt090-00059", ["h9", "h15"], "no such person in the record"),
    ("glt090-00509", ["p1"], "two different fathers named Abdullah entered as one person"),
    ("glt090-00108", ["h7"], "the same person as h5"),
    ("glt090-00392", ["h8"], "the same person as h5 (Mihayilo, father of Kostanti and Yanbolino)"),
    ("glt090-00442", ["h6"], "the same person as h7 (Yanaki, husband and agent of Ezmerağda)"),
    ("glt090-00427", ["h18"], "the same person as h7"),
]

# (record, places, reason)
DROP_PLACES = [(r, [p], "not named in the record") for r, p in (
    ("glt090-00015", "p1"), ("glt090-00166", "p1"), ("glt090-00345", "p1"), ("glt090-00381", "p1"), ("glt090-00506", "p1"),
    ("glt090-00526", "p4"))]

# Dates in the translations that differ from the source: (record, language, wrong words, right words); the last occurrence is replaced.
# The date columns of the dataset are parsed from the source itself and were not affected.
DATES = [(f"glt090-00{r}", l, a, b) for r, l, a, b in (
    [(r, "en", "tenth", "eleventh") for r in ("034", "114", "117", "119", "199", "200", "206", "335", "513", "532")]
    + [(r, "en", "tenth", "twelfth") for r in ("203", "204", "210")]
    + [(r, "tr", "onuncu günü", "on birinci günü") for r in ("114", "117", "119", "512", "513", "532")]
    + [(r, "tr", "10 Şevval 1073", "11 Şevval 1073") for r in ("199", "200", "206")]
    + [(r, "tr", "10 Şevval 1073", "12 Şevval 1073") for r in ("203", "204", "210")]
    + [("512", "en", "10th", "11th"), ("228", "en", "tenth", "fourteenth"), ("228", "tr", "10 Şevval 1073", "14 Şevval 1073"),
       ("034", "tr", "10 Receb 1073", "11 Receb 1073"), ("335", "tr", "10 Zilka‘det 1073", "11 Zilka‘det 1073"),
       ("022", "tr", "27 Recep 1073", "23 Recep 1073"), ("029", "tr", "27 Receb 1073", "24 Receb 1073"),
       ("039", "tr", "27 Receb 1073", "22 Receb 1073"), ("039", "en", "twenty-seventh day", "twenty-second day"),
       ("054", "tr", "8 Şaban 1073", "5 Şaban 1073"), ("093", "tr", "yedinci günü", "beşinci günü"),
       ("138", "tr", "yirmi yedinci günü bin on yedmiş üç", "yirminci günü bin yetmiş üç"),
       ("361", "en", "eighth", "eighteenth"), ("361", "tr", "sekizinci günü", "on sekizinci günü"), ("368", "en", "twentieth", "twenty-first"),
       ("495", "tr", "1 Muharrem 1074", "6 Muharrem 1074"),
       ("014", "tr", "bin on üç yılın", "bin yetmiş üç yılının"), ("049", "tr", "bin on üç yıl", "bin yetmiş üç yılı"), ("102", "tr", "bin on üç", "bin yetmiş üç"),
       ("119", "tr", "bin on yedi", "bin yetmiş üç"), ("152", "tr", "bin on yedi", "bin yetmiş üç"), ("181", "tr", "bin on yedi", "bin yetmiş üç"),
       ("190", "tr", "bin on yedi", "bin yetmiş üç"), ("464", "tr", "bin on yedi", "bin yetmiş üç"), ("482", "tr", "bin on yedi", "bin yetmiş dört"),
       ("525", "tr", "bin on yedi", "bin yetmiş dört"), ("482", "en", "1071", "1074"), ("180", "tr", "1167", "1067"), ("180", "en", "1167", "1067"),
       ("180", "tr", "1173", "1073"), ("180", "en", "1173", "1073"), ("353", "en", "sixty-three", "seventy-three"), ("372", "en", "1173", "1073"),
       ("372", "tr", "bin yüz yetmiş üç", "bin yetmiş üç"), ("514", "tr", "1474", "1074"), ("521", "tr", "1374", "1074"), ("527", "en", "1174", "1074"),
       ("527", "tr", "bin yüz yetmiş dört", "bin yetmiş dört")])]

# Translations rewritten by hand: data/hand_records/translations.json
# Placeholders the model put where the witnesses' names belong
WITNESS_LIST = {"glt090-00525": ("[Şahitler listesi].", "[Witness list].")}

# (record, place, name as quoted): a village on the island of Marmara, not Arnavutköy on the Bosphorus
PLACE_NAMES = [("glt090-00439", "p2", "Arnavud nâm karye")]
