"""Hand corrections across released registers (no API calls). Idempotent.

1. Non-Latin tokens that Hy4 Flash let slip into English/Turkish fields (Chinese, Japanese, Korean
   words such as '代理' for 'agent'); each replaced by hand with the intended word, checked against
   the transcription where the meaning was not obvious.
2. Misreadings found by reading records against the source (bab151-00397, ist147-00110, mah003-00126,
   evk673-00058).
3. Istanbul's Ottoman names (Der-aliyye, Dersa'âdet, Âsitâne ...) as city places: case and possessive
   endings the model copied from the text are removed so the name is the dictionary form and geocodes.

Every change is logged in record_ambiguity_flags as 'curation: ...'.
Run after curate_auto.py / curate_generic.py, then geocode and build.
"""
import functools
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from ottoman_ledger.validate import fold, supported  # noqa: E402

D = Path(__file__).resolve().parents[1] / "work" / "extractions" / "hy4-flash"
@functools.cache
def SOURCES() -> dict:
    """record id -> transcription text, from the corpus."""
    out = {}
    for line in (D.parents[1] / "corpus" / "records.jsonl").read_text(encoding="utf-8").split("\n"):
        if line.strip():
            r = json.loads(line)
            out[r["record_id"]] = r["text"]
    return out


# released registers; add new ones here
VOLS = ("glt007", "usk056", "eyp082", "bab151", "ada001", "ist147", "ana001", "mah003", "evk673", "has010", "blt001", "evm001", "rsm080", "bsk063", "ahi001", "krt001", "ksm059", "tph002", "usk001", "dpm001", "mpm001", "glt005", "eyp003", "has003")

# (record, old text, new text): replaced in every string field of the extraction
TEXT = [
    ("has003-00042", "ve bir habbe甚至 hak", "ve bir habbe dahi hak"),
    ("has003-00062", "arзан bir parmak", "arzan bir parmak"),
    ("has003-00092", "新 akd-i cedîd", "akd-i cedîd"),
    ("has003-00109", "açıklanan/一 Müslümanların", "açıklanan Müslümanların"),
    ("has003-00118", "The judge坐在 this", "The judge, sitting in this"),
    ("has003-00164", "had面对面? [read: face-to-face] confirmed", "had face to face confirmed"),
    ("has003-00257", "appendages and附属,", "appendages and appurtenances,"),
    ("has003-00262", "The女方's declaration", "The woman's declaration"),
    ("eyp003-00004", "judges of Islam,选择 of the governors", "judges of Islam, choicest of the governors"),
    ("eyp003-00044", "İbrahim面对面 and verbally", "İbrahim face to face and verbally"),
    ("eyp003-00047", "No separate蝗date", "No separate date"),
    ("eyp003-00063", "two thousand当前-current", "two thousand current"),
    ("eyp003-00093", "taraf较强的 öneri ve kabul", "tarafların îcâb ve kabulü"),
    ("eyp003-00115", "after his代理 authority", "after his proxy authority"),
    ("eyp003-00123", "ikrar eden上述 kişinin", "ikrar eden mezkûr kişinin"),
    ("eyp003-00145", "ücret miktarı转录 boş", "ücret miktarı transkripsiyonda boş"),
    ("eyp003-00219", "whose代理 authority", "whose proxy authority"),
    ("eyp003-00269", "The defendants'称重 claim", "The defendants' claim"),
    ("eyp003-00298", "Küçük Suyolcu,附属 to", "Küçük Suyolcu, attached to"),
    ("eyp003-00335", "The望 identity", "The identity"),
    ("glt005-00064", "by代理 [via agency]", "by proxy [via agency]"),
    ("glt005-00065", "骑马官 / cavalry officer", "sipahi / cavalry officer"),
    ("glt005-00164", "whose代理 authority", "whose agency authority"),
    ("glt005-00164", "黄疸? no", "not stated"),
    ("glt005-00167", "The記 record places", "The record places"),
    ("glt005-00194", "by way of代理", "by way of agency"),
    ("glt005-00238", "ait olup о ikiye", "ait olup o ikiye"),
    ("mpm001-00008", "meclis这边自身身份明确 olan", "meclisde kimliği belli olan"),
    ("mpm001-00061", "zatı同样 tanınmış", "zatı aynı şekilde tanınmış"),
    ("mpm001-00063", "Deed of代理 (legal agency)", "Deed of agency (vekâlet)"),
    ("mpm001-00063", "the said代理 as", "the said agency as"),
    ("mpm001-00084", "mütevelli,无偿ly relinquished", "mütevelli, gratuitously relinquished"),
    ("mpm001-00099", "hâl,对口 farklı", "hâl, farklı"),
    ("mpm001-00182", "Deed of代理 (court deed)", "Deed of agency (court deed)"),
    ("mpm001-00193", "婚姻Conditions?", "Marriage conditions?"),
    ("mpm001-00199", "those穆slim identifiers", "those Muslim identifiers"),
    ("mpm001-00233", "Ali'nin服务器 nakit", "Ali'nin nakit"),
    ("mpm001-00257", "kitabın已经开始? sayfasını imzalayan", "kitabın sadrını imzalayan"),
    ("mpm001-00264", "by virtue of代理 (agency)", "by virtue of agency (vekâlet)"),
    ("mpm001-00270", "şahsı同样 tanınan", "şahsı aynı şekilde tanınan"),
    ("mpm001-00281", "Deed of代理 (legal agency)", "Deed of agency (vekâlet)"),
    ("mpm001-00285", "the署名 [scribe?]", "the signatory [scribe?]"),
    ("mpm001-00313", "alacak hakkı;販売代金の残額", "alacak hakkı; satış bedelinin kalanı"),
    ("mpm001-00337", "代理_authority_proof", "agency_authority_proof"),
    ("mpm001-00345", "the签名 of the sadr-ı", "the signature of the sadr-ı"),
    ("mpm001-00354", "aldıktan之后, söz", "aldıktan sonra, söz"),
    ("mpm001-00406", "enver)之处 sözünü", "enver)de sözünü"),
    ("mpm001-00411", "Vekîl,列举 edilen", "Vekîl, sayılan"),
    ("mpm001-00415", "代理_divorce_by_mutual_consent", "agency_divorce_by_mutual_consent"),
    ("mpm001-00443", "The面积的 measurement", "The area measurement"),
    ("mpm001-00449", "İstişhad覆盖了 hakikaten", "İstişhad olunduklarında hakikaten"),
    ("mpm001-00509", "her约 three-year-old", "her roughly three-year-old"),
    # the model claimed a Cyrillic letter in the source; the transcription has none (it was the model's own)
    ("mpm001-00521", "word in evidence quoted as 'terekе' from user text where exact title may be tereke",
     "the word 'tereke' is quoted as in the source"),
    ("dpm001-00101", "' with Latin 'е'; source passage otherwise supports", "'; the source passage supports"),
    ("dpm001-00050", "the诱因 of this", "the cause of this"),
    ("dpm001-00054", "was身份 identified", "was identified"),
    ("dpm001-00104", "beyanını各自 tasdik", "beyanını her biri tasdik"),
    ("dpm001-00141", "kavli根据 göre", "kavline göre"),
    ("dpm001-00389", "by virtue of代理 acting", "by virtue of agency acting"),
    ("dpm001-00419", "kimliği同样 tanıtılan", "kimliği aynı şekilde tanıtılan"),
    ("dpm001-00471", "freehold我现在 only", "freehold now only"),
    ("dpm001-00473", "no good相处 between", "no good relations between"),
    ("dpm001-00523", "the的有效 provision", "the valid provision"),
    ("dpm001-00546", "the代理人 of his", "the agent of his"),
    ("dpm001-00593", "Olan情况的 talep", "Olan durum, talep"),
    ("dpm001-00653", "yüz ot三十 dört sehmi", "yüz otuz dört sehmi"),
    ("dpm001-00665", "宫殿?", "settlement payment order"),
    ("dpm001-00738", "by代理 (as agent)", "by proxy (as agent)"),
    ("dpm001-00777", "kind of粗 abusive", "kind of crude abusive"),
    ("usk001-00142", "the покупатель/buyer", "the buyer"),
    ("usk001-00169", "the正文 records", "the main text records"),
    ("usk001-00409", "with its附属 items", "with its appurtenances"),
    ("usk001-00467", "bir进一步 toplam", "bir toplam"),
    ("usk001-00480", "appendages and附件,", "appendages and appurtenances,"),
    ("usk001-00499", "with a特征 described", "with a feature described"),
    ("usk001-00541", "No separate贵重 compensation", "No separate compensation"),
    ("usk001-00567", "treats the事件 as", "treats the event as"),
    ("usk001-00595", "The三名 witnesses", "The three witnesses"),
    ("usk001-00680", "The洁净ness/status", "The probity/status"),
    ("usk001-00684", "208头, at", "208 head, at"),
    ("usk001-00779", "926 yılının aylarından写作? tarihinde yazıldı", "926 yılında yazıldı"),
    ("tph002-00138", "The事件 was recorded", "The event was recorded"),
    ("tph002-00557", "stated;的倍数 no hijri", "stated; no hijri"),
    ("tph002-00647", "zimmîs four船上 timbers/irons known", "zimmîs four galley (kadırga) irons known"),
    ("tph002-00731", "No房租/lease rent", "No lease rent"),
    ("ksm059-00037", "guardianship, the效 efendi,", "guardianship, the said efendi,"),
    ("ksm059-00039", "by virtue of代理 [agency]", "by virtue of vekâlet [agency]"),
    ("ksm059-00063", "the noble签名 of the chief", "the noble signature of the chief"),
    ("ksm059-00063", "around ‘noble签名’;", "around ‘noble signature’;"),
    ("ksm059-00073", "şahsiyeti同样 şer‘î", "şahsiyeti yine şer‘î"),
    ("ksm059-00073", "the sublime门槛, the", "the sublime threshold (Porte), the"),
    ("ksm059-00102", "zimmetlerini作为 asâletle", "zimmetlerini asâletle"),
    ("ksm059-00114", "The性别 of Ali", "The gender of Ali"),
    ("ksm059-00158", "doğru sözlü自由 Müslüman", "doğru sözlü hür Müslüman"),
    ("ksm059-00180", "appurtenances and附属, all", "appurtenances and dependencies, all"),
    ("ksm059-00224", "the实际情况 in his", "the actual situation in his"),
    ("ksm059-00288", "salih尊敬的 hür", "salih, saygın hür"),
    ("ksm059-00341", "benim选择 vasiyy-i muhtârımın", "benim seçtiğim vasiyy-i muhtârımın"),
    ("ksm059-00380", "terekе_inventory_beyтülm al", "tereke_inventory_beytulmal"),
    ("ksm059-00410", "hasta管控 olduğum", "hasta olduğum"),
    ("ksm059-00426", "by代理 on behalf", "by proxy on behalf"),
    ("krt001-00047", "torch-faggots足够的 to", "torch-faggots sufficient for"),
    ("krt001-00072", "mezkûr yıl书写ıldı.", "mezkûr yıl yazıldı."),
    ("krt001-00085", "jewellery,金属 and household", "jewellery, metalware and household"),
    ("krt001-00119", "calendar date;状态 describes", "calendar date; the status describes"),
    ("krt001-00143", "Halil Ağa as代理 to receive", "Halil Ağa as agent to receive"),
    ("krt001-00147", "Large铜? tray", "Large copper? tray"),
    ("krt001-00152", "whose代理 (legal agency)", "whose vekâlet (legal agency)"),
    ("krt001-00280", "several物品 terms", "several item terms"),
    ("krt001-00322", "The closing处的 reference", "The closing reference"),
    ("krt001-00332", "the current银 akçe", "the current silver akçe"),
    ("krt001-00380", "naip车辆的örneklerinden", "naiplerin örneklerinden"),
    ("krt001-00395", "Emir,官ollarını uyarmak", "Emir, yetkilileri uyarmak"),
    ("krt001-00408", "may your稳定的 status", "may your stable status"),
    ("krt001-00433", "A group of非-Muslim villagers", "A group of non-Muslim villagers"),
    ("krt001-00447", "the事务 men of the", "the men of affairs of the"),
    ("krt001-00459", "mezbûr yediyle凝胶", "mezbûr yediyle"),
    ("krt001-00461", "dörtte üçü则 beytülmale", "dörtte üçü ise beytülmale"),
    ("ahi001-00102", "precise份额/hisse values", "precise hisse values"),
    ("ahi001-00185", "by virtue of代理 and said", "by virtue of agency and said"),
    ("ahi001-00243", "erba‘în平安? (kırk günlük)", "erba‘în (kırk günlük)"),
    ("ahi001-00243", "as erba‘în平安?;", "as erba‘în;"),
    ("ahi001-00281", "ikrar edenin cf正确的有kelimâtını", "ikrar edenin söylediği sözleri"),
    ("ahi001-00406", "1064;语的 ArabicRendering may", "1064; the Arabic rendering may"),
    ("ahi001-00413", "a代理 established", "an agency established"),
    ("ahi001-00429", "verip指定的 zikirleri", "verip belirlenen zikirleri"),
    ("ahi001-00436", "was made,面对面 confirmed", "was made, confirmed face to face"),
    ("ahi001-00455", "yerinde各自 şer‘î", "yerinde her biri şer‘î"),
    ("ahi001-00455", "söyleyerek各自 şer‘î", "söyleyerek her biri şer‘î"),
    ("ahi001-00458", "ve указанный Ramazan", "ve mezbûr Ramazan"),
    ("ahi001-00477", "Saltana;温度和 the text", "Saltana; the text"),
    ("ahi001-00493", "mülküm锌incirinden", "mülkümden"),
    ("bsk063-00010", "eşi/veкili", "eşi/vekili"),
    ("bsk063-00036", "was made,面对面 confirmed", "was made, confirmed face to face"),
    ("bsk063-00054", "separate完成 transaction", "separate completed transaction"),
    ("bsk063-00074", "by回指 rather", "by back-reference rather"),
    ("bsk063-00138", "o时间的 geçerli", "o zamanki geçerli"),
    ("bsk063-00158", "奴隶_azad_ve_itak", "slave_azad_ve_itak"),
    ("bsk063-00159", "and陈述ed as follows", "and stated as follows"),
    ("bsk063-00193", "Beşiktaş附属 to Galata", "Beşiktaş attached to Galata"),
    ("bsk063-00205", "gördüklerini各自 bildirdiler", "gördüklerini ayrı ayrı bildirdiler"),
    ("bsk063-00213", "çubuk容量为 five dönüm", "çubuk, beş dönüm"),
    ("bsk063-00317", "and必要 to be paid", "and necessary to be paid"),
    ("bsk063-00330", "Pîrî/Piri Bešе", "Pîrî/Piri Beşe"),
    ("bsk063-00331", "as地点 names", "as place names"),
    ("bsk063-00344", "the保护区 of Galata", "the jurisdiction of Galata"),
    ("bsk063-00346", "Mahkeme görevlisi,缺陷rather: bu", "Mahkeme görevlisi: bu"),
    ("rsm080-00010", "When the突发 death", "When the sudden death"),
    ("rsm080-00031", "The exact就读 of", "The exact reading of"),
    ("rsm080-00115", "oturacak,然后从 after him mezkûr", "oturacak, ondan sonra mezkûr"),
    ("rsm080-00127", "the正确 appraisers", "the correct appraisers"),
    ("rsm080-00162", "and核实ed it verbally", "and confirmed it verbally"),
    ("rsm080-00179", "(编辑者标题，现代土耳其语：", "(Editör başlığı: "),
    ("rsm080-00186", "Mehmed Çelebi'ye,两个人 tarafından", "Mehmed Çelebi'ye, iki kişi tarafından"),
    ("rsm080-00213", "sublime门槛, who", "sublime threshold (Porte), who"),
    ("rsm080-00236", "部分_payment_receipt", "partial_payment_receipt"),
    ("rsm080-00259", "yüz çevirme旧旧 oldu;", "yüz çevirme oldu;"),
    ("rsm080-00261", "olan两 yüz yirmi", "olan iki yüz yirmi"),
    ("rsm080-00288", "uncertain数字 appear", "uncertain numbers appear"),
    ("evm001-00023", "Geçmiş hesap控制 için", "Geçmiş hesabın denetimi için"),
    ("evm001-00071", "listed as电荷/items without", "listed as items without"),
    ("evm001-00073", "no容量的 or descriptive", "no capacity or descriptive"),
    ("evm001-00075", "iki进一步 Fâtıma kaydı", "iki ayrı Fâtıma kaydı"),
    ("evm001-00096", "the end/最后 part", "the end part"),
    ("evm001-00132", "geçmişтен", "geçmişten"),
    ("evm001-00168", "stated;工资 amounts", "stated; wage amounts"),
    ("evm001-00174", "gerekli masraf名称: yılda", "gerekli masraf: yılda"),
    ("evm001-00242", "keyl of透镜? [erz]", "keyl of rice [erz]"),
    ("evm001-00280", "The重复 entry", "The duplicate entry"),
    ("blt001-00014", "The语法 of", "The grammar of"),
    ("blt001-00019", "future管理人员 are", "future administrators are"),
    ("blt001-00054", "and附属 things", "and dependent things"),
    ("blt001-00060", "through代理 authority", "through proxy authority"),
    ("blt001-00073", "No份额/division", "No division"),
    ("blt001-00157", "Arabic文本;", "Arabic text;"),
    ("blt001-00161", "the的具体 kasaba", "the specific kasaba"),
    ("blt001-00169", "The具体内容 of", "The specific content of"),
    ("blt001-00208", "müteveffâ azatlı成本控制ının", "müteveffâ azatlısının"),
    ("blt001-00231", "istişhad 이후 şöyle", "istişhad sonrası şöyle"),
    ("blt001-00244", "The食盐/ulûfe", "The ulûfe"),
    ("blt001-00280", "by代理人 Ahmed", "by agent Ahmed"),
    ("blt001-00362", "inkârın确切 lafzı", "inkârın tam lafzı"),
    ("blt001-00373", "as代理 (legal", "as vekîl (legal"),
    ("blt001-00375", "a代理ship established", "an agency established"),
    ("blt001-00415", "whose代理 (agency)", "whose vekâlet (agency)"),
    ("blt001-00432", "acknowledgement面对面 and", "acknowledgement face to face and"),
    ("blt001-00508", "exalted门槛/porte.", "exalted threshold (porte)."),
    ("blt001-00530", "The代理 of the exalted", "On behalf of the exalted"),
    ("blt001-00561", "No价格为 stated", "No price is stated"),
    ("blt001-00568", "made a的决定 regarding", "made a decision regarding"),
    ("has010-00004", "The文本 distinguishes", "The text distinguishes"),
    ("has010-00098", "all its附属 and", "all its dependencies and"),
    ("has010-00155", "The动因/legal effect", "The legal effect"),
    ("ada001-00085", "Bešе", "Beşe"),
    ("ana001-00053", "kimselerден", "kimselerden"),
    ("evk673-00173", "гыyabımda", "gıyabımda"),
    ("ist147-00018", "22 L [Recep]", "22 L [Şevvâl]"),
    ("ada001-00065", "kendi nefsi作为 asâleten", "kendi nefsinden asâleten"),
    ("ana001-00013", "The语 phrase", "The phrase"),
    ("ana001-00056", "within the连续 sequence", "within the continuous sequence"),
    ("ana001-00062", "submitted report柔软:", "submitted report:"),
    ("ana001-00076", "ref'inden后在 müteveffâ babanın", "ref'inden sonra, müteveffâ babasının"),
    ("ana001-00119", "as最初的 holders", "as the original holders"),
    ("bab151-00054", "和中", "ibrâ-i âmm-ı râfi‘u’l-hısâm ile ibrâ ve ıskāt eylediğimde"),
    ("bab151-00071", "the代理人 of", "the agent of"),
    ("bab151-00108", "all附属 and", "all dependencies and"),
    ("bab151-00167", "by代理 (as agent)", "by proxy (as agent)"),
    ("bab151-00180", "the 선택? [chosen] testamentary", "the chosen (muhtâr) testamentary"),
    ("bab151-00214", "tevliyet给我 ahz", "tevliyet sıfatıyla ahz"),
    ("bab151-00233", "Simaven’i内径rdirip", "Simaven’i ayartıp"),
    ("bab151-00338", "Hüseyin'in上述 borçlardan", "Hüseyin'in söz konusu borçlardan"),
    ("bab151-00397", "in the事件", "in the incident"),
    ("evk673-00034", "A代理 claims", "An agent claims"),
    ("evk673-00039", "by her代理 in guardianship", "by her agent in guardianship"),
    ("evk673-00053", "as his代理 in", "as his agent in"),
    ("evk673-00069", "in his手的 under", "in his hands under"),
    ("evk673-00069", "single-piece代理 deed", "single-piece proxy deed"),
    ("evk673-00069", "general absolute代理 in", "general absolute agent in"),
    ("evk673-00106", "gayib olan上述 kadınların", "gayib olan söz konusu kadınların"),
    ("evk673-00106", "the内容 limited", "the purport limited"),
    ("evk673-00118", "authorized代理 number", "authorized proxy number"),
    ("evk673-00118", "hayatında规定 üzere", "hayatında intikal yoluyla"),
    ("evk673-00150", "some健康管理 terms", "some terms"),
    ("evk673-00150", "administrator and享有 full control", "administrator and has full control"),
    ("evk673-00154", "among the附属 foundations", "among the annexed foundations"),
    ("evk673-00157", "copying or转录 inconsistency", "copying or transcription inconsistency"),
    ("evk673-00162", ",把自己的 velâyet sıfatıyla", ", velâyet sıfatıyla"),
    ("evk673-00171", "by way of代理 (as agent)", "by way of proxy (as agent)"),
    ("evk673-00202", "换算 basis:", "Conversion basis:"),
    ("evk673-00219", "guruşun目前的 bedel-i", "guruşun şimdiki bedel-i"),
    ("evk673-00220", "by双层 lease (icâreteyn)", "by double-rent lease (icâreteyn)"),
    ("evk673-00235", "icâreteyn考古 tasarrufu", "icâreteyn yoluyla tasarrufu"),
    ("evk673-00235", "the minor女孩 Hadice", "the minor girl Hadice"),
    ("eyp082-00063", "the连续的 reference", "the continuous reference"),
    ("eyp082-00073", "all its附属 and", "all its dependencies and"),
    ("eyp082-00079", "No独立的 registration", "No independent registration"),
    ("eyp082-00088", "its other附属 and", "its other dependencies and"),
    ("eyp082-00155", "İsmihân's声明", "İsmihân's statement"),
    ("eyp082-00185", "The份额/specific share", "The specific share"),
    ("eyp082-00186", "thread商人/spinner", "thread merchant/spinner"),
    ("eyp082-00199", "一些 da‘vâ allegations", "Some da‘vâ allegations"),
    ("glt007-00114", "descriptive特征", "descriptive feature"),
    ("glt007-00150", "his代理 (legal agent)", "his legal agent"),
    ("glt007-00169", "the外部 editorial heading", "the external editorial heading"),
    ("glt007-00187", "gözettikten之后 şahitlerin", "gözettikten sonra şahitlerin"),
    ("glt007-00221", "unrestricted代理 (vekil-i mutlak)", "unrestricted agency (vekil-i mutlak)"),
    ("ist147-00013", "appears asインストールed in", "appears as stated in"),
    ("ist147-00027", "ve同样 şekilde", "ve aynı şekilde"),
    ("ist147-00030", "her biri这样 taahhüt", "her biri bu şekilde taahhüt"),
    ("ist147-00064", "deputies of the fine秤 and honey customs offices",
     "deputies of the flour (dakīk) and honey (asel) kapans (public weighing-houses)"),
    ("ist147-00107", "is复杂 in the wording", "is complex in the wording"),
    ("ist147-00120", "the用户提供 text", "the source text"),
    ("ist147-00128", "ikindi之后 on birinci saatte", "ikindiden sonra saat on birde"),
    ("mah003-00013", "The编辑 heading", "The editor's heading"),
    ("mah003-00033", "eşi讨论了 ? — bu metinde “firâşından hâsıl” yani eşinden doğmuş; ve sadriye",
     "firâşından (nikâhından) doğmuş olup sadriye"),
    ("mah003-00044", "on dok十九 gün", "on dokuz gün"),
    ("mah003-00047", "after确定 of heirs", "after determination of heirs"),
    ("mah003-00115", "A代理人 Ḥüseyin", "An agent, Ḥüseyin"),
    ("mah003-00126", "it is recorded as月 9 only if interpreted as Rebî‘ülevvel from the date wording, which is uncertain",
     "'Ra' is the standard abbreviation of Rebî‘ülevvel (month 3)"),
    ("mah003-00127", "geçen,同样 kimliği", "geçen, aynı şekilde kimliği"),
    ("mah003-00130", "claim by代理 on behalf", "claim by proxy on behalf"),
    ("mah003-00136", "haksız ve归入 olmayan biçimde", "fuzûlî ve haksız biçimde"),
    ("mah003-00136", "Only相对 timing", "Only relative timing"),
    ("usk056-00029", "öldüğü için (天?) nakit", "öldüğü için nakit"),
    ("usk056-00050", "Sicil写出 şekli", "Sicilin yazılış şekli"),
    ("usk056-00215", ",或不 yazıldı", ", yazıldı"),
    ("usk056-00249", "Soruから sonra", "Sorudan sonra"),
    ("usk056-00297", "Merhumu支付 bârgir bedelinden", "Merhumda bârgir bedelinden"),
    ("usk056-00411", "The amount范围 of", "The amount of"),
    # bab151-00397: 'cerîdede mastûrü'l-esâmî on beş nefer Müslimîn ile' is the inspection party
    # (the usual keşf formula), not fifteen further victims
    ("bab151-00397", "and upon going to Molla Abdullah b. Sefer, who had been killed with fifteen Muslims whose names are "
     "written in the register, and looking at his limbs",
     "and, together with fifteen Muslims whose names are written in the list, upon going to the murdered Molla Abdullah "
     "b. Sefer and looking at his limbs"),
    ("bab151-00397", "cerîdede isimleri yazılı on beş Müslüman ile öldürülen Molla Abdullah b. Sefer’in üzerine varılmış",
     "öldürülen Molla Abdullah b. Sefer’in üzerine cerîdede isimleri yazılı on beş Müslüman ile birlikte varılmış"),
    ("bab151-00397", "inspected the body of Molla Abdullah b. Sefer, killed with fifteen named Muslims in a house in Soğan Ağa neighbourhood",
     "inspected, together with fifteen Muslims named in the list, the body of Molla Abdullah b. Sefer, who had been "
     "killed in a house in Soğan Ağa neighbourhood"),
    ("bab151-00397", "Molla Abdullah b. Sefer is described as killed with fifteen Muslims whose names are written in the register.",
     "Molla Abdullah b. Sefer is described as murdered; the inspection was made together with fifteen Muslims whose "
     "names are written in the list."),
    ("bab151-00397", "Molla Abdullah b. Sefer'in, cerîdede isimleri yazılı on beş Müslüman ile birlikte öldürüldüğü bildirilir.",
     "Molla Abdullah b. Sefer'in öldürüldüğü bildirilir; keşif, cerîdede isimleri yazılı on beş Müslüman ile birlikte yapılmıştır."),
    ("bab151-00397", "Names of the fifteen Muslims are said to be written in the register",
     "Names of the fifteen Muslims who accompanied the inspection are said to be written in the list"),
    # ist147-00110: mevtû'a = a slave woman taken as concubine, not 'dead'
    ("ist147-00110", "a dead female slave from among the Chian captives",
     "a slave concubine (câriye-i mevtû’a) from among the Chian captives"),
    ("ist147-00110", "a Muslim female slave of her deceased owner",
     "his Muslim slave concubine (câriye-i müslime-i memlûke-i mevtû’a)"),
    # 'iki yüz doksan senesi' (290) is impossible in a 1196-97 record; keep the written year, flag it
    ("dpm001-00139", "the latter part of 290", "the latter part of the year written as 290 (probably 1190)"),
    ("dpm001-00139", "290 senesi evâhirinde", "290 (muhtemelen 1190) senesi evâhirinde"),
]
TEXT_NOTES = {
    "bab151-00397": "the fifteen listed Muslims are the inspection party, not further victims "
                    "('cerîdede mastûrü'l-esâmî on beş nefer Müslimîn ile ... üzerine varılıp'); "
                    "translations, summary, event e4 corrected",
    "ist147-00110": "câriye-i mevtû'a translated as 'slave concubine', not 'dead female slave'",
    "mah003-00126": "registration month 'Ra' = Rebî‘ülevvel (3), model value 9 corrected",
}

# (record, event, amount index, field updates, note): amounts checked by hand against the transcription
AMOUNTS = [
    ("has003-00029", "e2", 0, {"value": 2100.0}, "'iki bin yüz ... akçe' = 2,100 (was 2,200)"),
    ("has003-00203", "e2", 0, {"value": 2100.0}, "'iki bin yüz Osmânî' = 2,100 akçe (was 2,200)"),
    ("eyp003-00107", "e3", 1, {"value": 2100.0}, "'iki bin yüz ... akçe' = 2,100 (was 2,200)"),
    ("glt005-00088", "e4", 0, {"value_text": "yirmi bir bin iki yüz otuz beş akçe"}, "quoted text as in the source ('otanz' was a model typo)"),
    ("glt005-00227", "e1", 0, {"value_text": "kırk altı bin akçe"}, "quoted text as in the source ('altın' was a model typo)"),
    ("mpm001-00194", "e4", 0, {"value": 310.0, "value_text": "üç yüz on guruşunu"}, "'üç yüz on guruş' = 310 (was 300; the model dropped 'on')"),
    ("dpm001-00034", "e1", 1, {"value": 3.0}, "'küllü yevm üçer para' = 3 para a day (was 0)"),
    ("dpm001-00266", "e1", 1, {"value": 130.0}, "'yüz otuz guruş' = 130 (was 30)"),
    ("dpm001-00346", "e20", 0, {"value_text": "iki bin yedi yüz elli iki guruşa"}, "quoted text as in the source (the model dropped 'iki')"),
    ("dpm001-00421", "e3", 0, {"value_text": "elli beş guruş"}, "quoted text as in the source ('elliş' was a model typo)"),
    ("dpm001-00486", "e5", 0, {"value": 255.0}, "'ikişer yüz elli beşer' = 255 each (was 250)"),
    ("dpm001-00486", "e5", 1, {"value": 255.0}, "'ikişer yüz elli beşer' = 255 each (was 250)"),
    ("dpm001-00511", "e4", 0, {"value": 0.0}, "'bir akçe ve bir habbe hakkım bâkī kalmamağla' = nothing remains (was 40)"),
    ("dpm001-00607", "e4", 2, {"value": 53.3}, "53 guruş 12 para = 53.3 guruş (was 53.12)"),
    ("dpm001-00709", "e1", 1, {"value": 4.375}, "4 guruş 15 para = 4.375 guruş (was 4.5)"),
    ("dpm001-00709", "e1", 2, {"value": 4.375}, "4 guruş 15 para = 4.375 guruş (was 4.5)"),
    ("dpm001-00709", "e1", 3, {"value": 4.375}, "4 guruş 15 para = 4.375 guruş (was 4.5)"),
    ("dpm001-00419", "e2", 0, {"value": 33.3333}, "33 guruş 40 akçe = 33 1/3 guruş (1 guruş = 40 para = 120 akçe; was 33.5)"),
    ("dpm001-00419", "e3", 1, {"value": 48.3333}, "48 guruş 40 akçe = 48 1/3 guruş (1 guruş = 40 para = 120 akçe; was 48.5)"),
    ("dpm001-00625", "e2", 0, {"value": 33.3333}, "33 guruş 40 akçe = 33 1/3 guruş (1 guruş = 40 para = 120 akçe; was 33.5)"),
    ("dpm001-00625", "e3", 0, {"value": 8.3333}, "8 guruş 40 akçe = 8 1/3 guruş (1 guruş = 40 para = 120 akçe; was 8.5)"),
    ("dpm001-00625", "e5", 0, {"value": 13.3333}, "13 guruş 40 akçe = 13 1/3 guruş (1 guruş = 40 para = 120 akçe; was 13.5)"),
    ("dpm001-00770", "e1", 0, {"value": 216.6667}, "216 guruş 80 akçe = 216 2/3 guruş (1 guruş = 40 para = 120 akçe; was 216.8)"),
    ("dpm001-00770", "e2", 0, {"value": 216.6667}, "216 guruş 80 akçe = 216 2/3 guruş (1 guruş = 40 para = 120 akçe; was 216.8)"),
    ("dpm001-00770", "e3", 0, {"value": 216.6667}, "216 guruş 80 akçe = 216 2/3 guruş (1 guruş = 40 para = 120 akçe; was 216.8)"),
    ("dpm001-00770", "e5", 1, {"value": 206.6667}, "206 guruş 80 akçe = 206 2/3 guruş (1 guruş = 40 para = 120 akçe; was 206.8)"),
    ("dpm001-00770", "e7", 0, {"value": 206.6667}, "206 guruş 80 akçe = 206 2/3 guruş (1 guruş = 40 para = 120 akçe; was 206.8)"),
    ("dpm001-00606", "e2", 1, {"value": 19.0417}, "18 guruş 38 para 11 akçe = 19.0417 guruş (1 guruş = 40 para = 120 akçe; was 18.038011)"),
    ("usk001-00689", "e2", 0, {"value": 453.0}, "'dört yüz altmış [elli üç]': the editor corrects altmış to elli üç, so 453 (was 463)"),
    ("usk001-00689", "e3", 0, {"value": 453.0}, "the same sum, 453 (was 463)"),
    ("usk001-00784", "e3", 0, {"value_text": "altı yüz otuz akçe"}, "quoted text as in the source ('otaz' was a model typo)"),
    ("tph002-00123", "e1", 0, {"value_text": "üç yüz kırk akçe"}, "quoted text as in the source ('kırak' was a model typo)"),
    ("tph002-00353", "e1", 0, {"value": 10200.0}, "'on bin iki yüz' = 10,200 (was 12,000)"),
    ("bab151-00268", "e2", 0, {"value": 231410.0}, "'iki yük otuz bir bin dört yüz on akçe' = 231,410 (was 210,410)"),
    ("bab151-00279", "e2", 1, {"value": 1140036.0}, "'on bir yük kırk bin otuz altı akçe' = 1,140,036 (was 11,040,036)"),
    ("bab151-00279", "e2", 2, {"value": 1142036.0}, "'on bir yük kırk iki bin otuz altı akçe' = 1,142,036 (was 11,042,036)"),
    ("bab151-00279", "e3", 0, {"value": 1142036.0}, "'on bir yük kırk iki bin otuz altı akçe' = 1,142,036 (was 11,042,036)"),
    ("bab151-00285", "e6", 0, {"value": 146.0, "value_text": "yüz kırk altı sehim"},
     "share is 146 of 160 sehim ('yüz altmış sehimden ... yüz kırk altı sehim'), was 180"),
    ("evk673-00071", "e2", 2, {"value": 3006.0}, "'üç bin altı zirâ‘' = 3,006 as written (was 3,606)"),
    ("evk673-00071", "e6", 0, {"value": 200.0}, "20,000 guruş at 100 guruş per lira = 200 lira (was 20)"),
    ("eyp082-00113", "e5", 0, {"value_text": "beş yük yirmi bin akçe", "currency_original": "akçe", "currency_normalized": "akce"},
     "520,000 is 'beş yük yirmi bin akçe', in akçe, not esedî guruş"),
    ("ist147-00019", "e15", 1, {"value": 1747.0},
     "'bin yedi kırk yedi forint' read 1,747 (edition omits 'yüz'): the stated total 6,520 only adds up with 1,747"),
    ("ist147-00019", "e15", 9, {"value": 2117.0}, "'iki bin yüz on yedi' = 2,117 = 1,526 + 441 + 150 (was 2,217)"),
    ("mah003-00122", "e1", 0, {"value": 2000.0, "value_text": "iki bin guruş"}, "principal 'iki bin guruş' = 2,000 (was 2,200)"),
    ("mah003-00127", "e6", 0, {"value": 728.583333, "currency_original": "guruş", "currency_normalized": "kurus"},
     "728 guruş 23 para 1 akçe = 728 + 23/40 + 1/120 guruş"),
    ("usk056-00024", "e1", 0, {"value_text": "kırk altı altın"}, "value_text as in the source ('kırk altı altın' = 46)"),
    ("evk673-00030", "e3", 0, {"currency_original": "guruş"}, "amount is in guruş (lira named only as the rate)"),
    ("evk673-00030", "e3", 1, {"currency_original": "guruş"}, "rate '100 guruş per lira' is in guruş"),
    ("evk673-00030", "e4", 0, {"currency_original": "guruş"}, "amount is in guruş (lira named only as the rate)"),
    ("evk673-00030", "e4", 1, {"currency_original": "guruş"}, "rate '100 guruş per lira' is in guruş"),
    ("evk673-00171", "e1", 3, {"currency_original": "guruş"}, "rate '100 guruş per lira' is in guruş"),
    ("bab151-00339", "e5", 0, {"value": 2.25}, "'iki keyl bir şinik' = 2 kile + 1 şinik (a quarter kile) = 2.25 (was 2.5)"),
    ("bab151-00339", "e5", 1, {"value": 2.25}, "'iki keyl bir şinik' = 2 kile + 1 şinik (a quarter kile) = 2.25 (was 2.5)"),
    ("bab151-00340", "e6", 0, {"value": 2.25}, "'iki keyl bir şinik' = 2 kile + 1 şinik (a quarter kile) = 2.25 (was 2.5)"),
    ("bab151-00340", "e6", 1, {"value": 2.25}, "'iki keyl bir şinik' = 2 kile + 1 şinik (a quarter kile) = 2.25 (was 2.5)"),
]
AMOUNTS += [
    ("ksm059-00010", "e8", 0, {"value": 121400.0}, "'bir yük yirmi bir bin dört yüz akçe' = 121,400 (was 121,000)"),
    ("ksm059-00038", "e3", 0, {"value_text": "elli bir bin dört yüz altmış üç akçe"}, "value text as in the source ('elli bir bin' = 51,463)"),
    ("ksm059-00074", "e8", 0, {"value": 391060.0}, "'üç yük doksan bir bin altmış akçe' = 391,060 (was 3,091,060)"),
    ("ksm059-00226", "e2", 1, {"value_text": "bin sekiz yüz kırk dört guruş"}, "value text was the loan term; the amount is 1,844 guruş"),
    ("ksm059-00239", "e2", 0, {"value_text": "meblağ-ı merkūm"}, "value text was a date phrase; the amount is the said sum"),
    ("ksm059-00401", "e3", 0, {"value_text": "elli bir bin dört yüz yetmiş akçe"}, "value text as in the source ('elli bir bin' = 51,470)"),
    ("krt001-00102", "e2", 0, {"value": 184.0}, "'yüz seksen dört kıt‘a esedî guruş' = 184 (was 164)"),
    ("ahi001-00016", "e1", 0, {"value": 1350000.0}, "'on üç yük elli bin akçe' = 1,350,000 (was 1,305,000)"),
    ("ahi001-00142", "e1", 0, {"value": 890.0},
     "unit price per cow: 'dokuzar yü[z] onar' is garbled in the edition; 890 = the stated total 22,250 / 25 cows (was 91)"),
    ("ahi001-00300", "e9", 0, {"value": 395049.0}, "'üç yük <<bin>> doksan beş bin kırk dokuz' = 395,049; << >> marks a deleted word (was 3,095,049)"),
    ("ahi001-00300", "e9", 2, {"value": 279788.0}, "'iki yük yetmiş dokuz bin yedi yüz seksen sekiz' = 279,788 (was 2,079,788)"),
    ("ahi001-00412", "e4", 1, {"value": 210000.0}, "'iki yük on bin' = 210,000; with 45,000 in cash it makes the stated 255,000 (was 215,000)"),
    ("ahi001-00423", "e6", 1, {"value": 12000.0}, "'on [i]ki bin fâide' = 12,000; its half is the 6,000 claimed (was 11,000)"),
    ("ahi001-00480", "e8", 0, {"value": 416.3125}, "416 guruş + rub‘ (1/4) + nısf sümün (1/16) = 416.3125 (was 416.5625)"),
    ("bsk063-00223", "e4", 1, {"value": 120.0}, "yearly rent 'yüz yirmi akçe' = 120 (was 125, the advance in guruş)"),
    ("bsk063-00342", "e1", 0, {"value": 1055.0}, "'bin elli beş ... akçe' = 1,055 (was 1,155)"),
    ("bsk063-00237", "e1", 2, {"value": 0.5}, "'iki tanesi bir akçeye' = two for one akçe, a unit price of 0.5; automatic change to 1 reverted"),
    ("rsm080-00213", "e2", 0, {"value_text": "meblağ-ı mezbûrun cümlesine"}, "value text was a date phrase; the amount is the said 5,200 kuruş"),
    ("bab151-00035", "e8", 0, {"value": 2500.0},
     "price 'iki bin beş guruş' is the later 'meblağ-ı mezbûr iki bin beş yüz guruş' (edition omits 'yüz'); automatic change to 2,005 reverted"),
    ("mah003-00029", "e3", 0, {"value": 4001.0}, "'ol mikdâr' refers back to 'dört bin bir guruş' = 4,001 (was 4,100)"),
    ("blt001-00562", "e6", 0, {"value": 20248.0}, "refers back to 'yirmi bin iki yüz kırk sekiz akçe' = 20,248 (was 22,248)"),
    ("blt001-00562", "e6", 1, {"value": 20248.0}, "refers back to 'yirmi bin iki yüz kırk sekiz akçe' = 20,248 (was 22,248)"),
    ("blt001-00562", "e7", 0, {"value": 20248.0}, "refers back to 'yirmi bin iki yüz kırk sekiz akçe' = 20,248 (was 22,248)"),
    ("rsm080-00185", "e7", 0, {"value": 900.0},
     "'meblağ-ı mezbûr dokuz riyâlî kuruş' is the earlier 'dokuz yüz riyâlî kuruş' (edition omits 'yüz'); automatic change to 9 reverted"),
    ("rsm080-00268", "e3", 1, {"value": 520000.0}, "'beş yük yirmi bin akçe' = 520,000 (a yük is 100,000; was 52,000)"),
    ("blt001-00086", "e2", 0, {"value": 116.0, "value_text": "yüz on altı altın sikke",
                               "evidence": "tâmmü’l-vezn sahîhü’l-ayâr yüz on altı altın sikke hakkı vardır"},
     "'yüz on altı altın sikke' = 116 gold coins (was 110; the model dropped 'altı')"),
    ("blt001-00103", "e2", 0, {"value_text": "yevmî on altı akçe", "evidence": "yevmî on altı akçe ulûfeye mutasarrıf olan"},
     "value text as in the source ('on altı akçe' = 16)"),
    ("has010-00021", "e2", 23, {"value_text": "üç aded direk yüz elli akçe"}, "value text as in the source ('aded')"),
    ("has010-00112", "e3", 0, {"value_text": "3770 yalnız üç bin"},
     "value text as in the source; the words continue in the next table cell ('yedi yüz yetmiş akçedir')"),
    ("has010-00010", "e2", 1, {"value": 120.0},
     "'yüz yirmisi bir guruş olmak vechi üzre' is the rate (120 akçe to the guruş), not 121; automatic change reverted"),
]
# (record, event, value texts, note): amount entries that are not amounts
DROP_AMOUNTS = [
    ("ist147-00007", "e1", ("sekizinci", "on dördüncü"), "room ordinals 'sekizinci', 'on dördüncü' are not quantities"),
    ("usk056-00047", "e4", ("birkaç bin akçe",), "'birkaç bin akçe' (several thousand) has no exact value; model had 3,000"),
    ("usk056-00047", "e5", ("birkaç bin akçe",), "'birkaç bin akçe' (several thousand) has no exact value; model had 3,000"),
    ("usk056-00339", "e1", ("bir mikdâr akçe",), "'bir mikdâr akçe' (some money) has no exact value; model had 0"),
]

# (record, model year, year in the text): the model spelled out a Hijri year wrongly in its English/Turkish
# text ('isneyn ve sittîn ve elf' as 1162, 'tis‘în ve elf' as 990). Each checked against the transcription;
# the date columns come from the parser and were already right. Verbatim quotes are never touched.
YEARS = [
    ("ada001-00007", 1267, 1167), ("ada001-00012", 1176, 1178), ("ada001-00016", 1177, 1178), ("ada001-00018", 1177, 1178),
    ("ada001-00019", 1187, 1178), ("ada001-00023", 1177, 1178), ("ada001-00065", 1178, 1177), ("ada001-00066", 1279, 1179),
    ("ada001-00074", 1280, 1180), ("ada001-00076", 1187, 1180), ("ada001-00078", 1187, 1180), ("ada001-00079", 1097, 1179),
    ("ada001-00080", 1187, 1180), ("ada001-00084", 1187, 1180), ("ada001-00085", 1280, 1180), ("ada001-00089", 1280, 1180),
    ("ada001-00093", 1281, 1181), ("ada001-00103", 1281, 1181), ("ada001-00118", 1282, 1182), ("ada001-00126", 1282, 1182),
    ("ada001-00136", 1282, 1182), ("ada001-00142", 1282, 1182), ("ada001-00147", 1282, 1182), ("ada001-00152", 1187, 1183),
    ("ada001-00159", 1283, 1183), ("ada001-00165", 1187, 1183), ("ahi001-00222", 1063, 1064), ("ahi001-00250", 1063, 1064),
    ("ahi001-00304", 1060, 1064), ("ahi001-00309", 1074, 1064), ("ahi001-00529", 1063, 1064), ("ana001-00006", 1090, 1190),
    ("ana001-00006", 1094, 1194), ("bab151-00010", 1243, 1143), ("bab151-00011", 1243, 1143), ("bab151-00017", 1243, 1143),
    ("bab151-00020", 1243, 1143), ("bab151-00023", 1243, 1143), ("bab151-00051", 1243, 1143), ("bab151-00052", 1243, 1143),
    ("bab151-00080", 1243, 1143), ("bab151-00087", 1243, 1143), ("bab151-00143", 1243, 1143), ("bab151-00162", 1243, 1143),
    ("bab151-00192", 1243, 1143), ("bab151-00196", 1243, 1143), ("bab151-00255", 1243, 1143), ("bab151-00292", 1243, 1143),
    ("bab151-00319", 1042, 1142), ("bab151-00409", 1243, 1143), ("bab151-00433", 1041, 1141), ("bab151-00433", 1221, 1121),
    ("blt001-00045", 913, 964), ("blt001-00448", 959, 965), ("blt001-00457", 1064, 964), ("bsk063-00033", 1162, 1062),
    ("bsk063-00040", 1050, 1057), ("bsk063-00043", 1162, 1062), ("bsk063-00071", 1162, 1062), ("bsk063-00098", 1162, 1062),
    ("bsk063-00114", 1162, 1062), ("bsk063-00144", 1162, 1062), ("bsk063-00163", 1162, 1062), ("bsk063-00278", 1262, 1062),
    ("bsk063-00332", 1061, 1063), ("eyp082-00003", 1067, 1076), ("eyp082-00086", 1168, 1086), ("eyp082-00087", 1181, 1081),
    ("eyp082-00119", 1158, 1058), ("eyp082-00119", 1181, 1081), ("eyp082-00129", 1675, 1075), ("glt007-00005", 989, 982),
    ("glt007-00026", 995, 985), ("glt007-00044", 905, 985), ("glt007-00076", 905, 985), ("has010-00006", 1080, 1085),
    ("has010-00010", 1050, 1085), ("has010-00017", 1080, 1085), ("has010-00019", 1050, 1085), ("has010-00020", 1850, 1085),
    ("has010-00021", 1850, 1085), ("has010-00024", 1050, 1085), ("has010-00025", 1080, 1085), ("has010-00028", 1186, 1086),
    ("has010-00029", 1066, 1086), ("has010-00032", 1006, 1086), ("has010-00033", 1066, 1086), ("has010-00034", 1006, 1086),
    ("has010-00035", 1068, 1086), ("has010-00047", 1066, 1086), ("has010-00057", 1080, 1087), ("has010-00060", 1080, 1087),
    ("has010-00062", 1070, 1087), ("has010-00063", 1187, 1087), ("has010-00064", 1080, 1087), ("has010-00073", 1080, 1087),
    ("has010-00074", 1187, 1087), ("has010-00075", 1170, 1087), ("has010-00076", 1080, 1087), ("has010-00088", 1090, 1089),
    ("has010-00101", 1090, 1089), ("has010-00102", 1090, 1089), ("has010-00103", 1090, 1089), ("has010-00106", 1090, 1089),
    ("has010-00107", 1090, 1089), ("has010-00108", 1090, 1089), ("has010-00110", 1090, 1089), ("has010-00111", 1090, 1089),
    ("has010-00112", 1090, 1089), ("has010-00114", 1090, 1089), ("has010-00115", 1090, 1089), ("has010-00121", 1090, 1089),
    ("has010-00122", 1090, 1089), ("has010-00123", 1090, 1089), ("has010-00125", 1090, 1089), ("has010-00132", 1000, 1090),
    ("has010-00139", 910, 1090), ("has010-00141", 1000, 1090), ("has010-00144", 990, 1090), ("has010-00148", 1000, 1090),
    ("has010-00149", 990, 1090), ("has010-00152", 990, 1090), ("has010-00153", 990, 1090), ("has010-00160", 990, 1090),
    ("has010-00166", 990, 1090), ("has010-00171", 990, 1090), ("has010-00184", 990, 1090), ("has010-00229", 1090, 1089),
    ("has010-00239", 1090, 1089), ("krt001-00077", 1220, 1120), ("krt001-00091", 1220, 1120), ("krt001-00107", 1220, 1120),
    ("krt001-00108", 1220, 1120), ("krt001-00133", 1128, 1122), ("krt001-00134", 1128, 1122), ("krt001-00138", 1222, 1122),
    ("krt001-00139", 1120, 1122), ("krt001-00147", 1128, 1122), ("krt001-00243", 1220, 1120), ("krt001-00249", 1220, 1120),
    ("krt001-00251", 1220, 1120), ("krt001-00252", 1220, 1120), ("krt001-00270", 1127, 1123), ("krt001-00306", 1128, 1122),
    ("krt001-00334", 1214, 1114), ("krt001-00402", 929, 1129), ("krt001-00423", 1131, 1130), ("krt001-00439", 1231, 1131),
    ("krt001-00464", 1233, 1133), ("krt001-00471", 1113, 1133), ("ksm059-00417", 1243, 1143), ("ksm059-00418", 1243, 1143),
    ("rsm080-00024", 1050, 1059), ("rsm080-00048", 959, 1059), ("rsm080-00054", 1050, 1059), ("rsm080-00063", 959, 1059),
    ("rsm080-00087", 959, 1059), ("rsm080-00100", 1094, 1059), ("rsm080-00129", 1050, 1059), ("rsm080-00140", 1050, 1059),
    ("rsm080-00143", 1000, 1059), ("rsm080-00147", 1050, 1059), ("rsm080-00154", 959, 1059), ("rsm080-00155", 1050, 1059),
    ("rsm080-00161", 1050, 1059), ("rsm080-00173", 1050, 1059), ("rsm080-00178", 1050, 1059), ("rsm080-00191", 1050, 1059),
    ("rsm080-00213", 1151, 1051), ("rsm080-00213", 1157, 1057), ("rsm080-00213", 1159, 1059), ("rsm080-00227", 950, 1059),
    ("rsm080-00246", 1009, 1059), ("rsm080-00270", 1050, 1059), ("rsm080-00272", 1050, 1059), ("rsm080-00278", 1050, 1059),
    ("usk056-00412", 915, 991),
    # added with v0.5 (dpm001, eyp003, glt005, has003, tph002, usk001), each checked against the source wording
    ("dpm001-00520", 1090, 1190), ("dpm001-00572", 1280, 1180), ("eyp003-00009", 993, 983), ("eyp003-00086", 993, 994),
    ("eyp003-00107", 993, 994), ("eyp003-00243", 993, 994), ("eyp003-00330", 999, 994), ("eyp003-00331", 993, 994),
    ("eyp003-00338", 993, 994), ("eyp003-00343", 993, 998), ("glt005-00017", 993, 983), ("glt005-00029", 993, 983),
    ("glt005-00116", 993, 983), ("glt005-00155", 993, 983), ("glt005-00178", 993, 983), ("glt005-00186", 939, 983),
    ("glt005-00191", 903, 983), ("glt005-00225", 989, 983), ("has003-00037", 1123, 1023), ("has003-00038", 1020, 1023),
    ("has003-00049", 1027, 1023), ("has003-00057", 1023, 1024), ("has003-00085", 1040, 1034), ("has003-00086", 1040, 1034),
    ("has003-00089", 1134, 1034), ("has003-00091", 1050, 1053), ("has003-00116", 1033, 1031), ("has003-00117", 1033, 1031),
    ("has003-00140", 900, 1009), ("has003-00142", 909, 1009), ("has003-00143", 909, 1009), ("has003-00144", 909, 1009),
    ("has003-00145", 909, 1009), ("has003-00147", 909, 1009), ("has003-00149", 900, 1009), ("has003-00153", 1033, 1031),
    ("has003-00163", 1023, 1031), ("has003-00185", 1172, 1072), ("has003-00190", 1172, 1072), ("has003-00197", 1172, 1072),
    ("has003-00202", 909, 1009), ("has003-00207", 1100, 1090), ("has003-00217", 1000, 1009), ("has003-00218", 900, 1009),
    ("has003-00224", 900, 1009), ("has003-00234", 1021, 1081), ("has003-00236", 1187, 1081), ("has003-00238", 1181, 1081),
    ("has003-00240", 1181, 1081), ("has003-00242", 1021, 1081), ("has003-00244", 1181, 1081), ("has003-00245", 1001, 1081),
    ("has003-00247", 1051, 1081), ("has003-00248", 1001, 1081), ("has003-00249", 1801, 1081), ("has003-00251", 1181, 1081),
    ("has003-00259", 1181, 1081), ("has003-00267", 1221, 1081), ("has003-00269", 1181, 1081), ("has003-00288", 1088, 1008),
    ("tph002-00184", 969, 966), ("tph002-00315", 969, 966), ("usk001-00046", 919, 920), ("usk001-00077", 919, 929),
    ("usk001-00160", 919, 920), ("usk001-00216", 920, 921), ("usk001-00260", 919, 921), ("usk001-00310", 920, 922),
    ("usk001-00313", 920, 922), ("usk001-00322", 920, 922), ("usk001-00331", 920, 922), ("usk001-00332", 920, 922),
    ("usk001-00336", 920, 922), ("usk001-00338", 920, 922), ("usk001-00340", 920, 922), ("usk001-00343", 920, 922),
    ("usk001-00357", 920, 922), ("usk001-00358", 920, 922), ("usk001-00360", 920, 922), ("usk001-00362", 920, 922),
    ("usk001-00363", 920, 922), ("usk001-00365", 920, 922), ("usk001-00368", 920, 922), ("usk001-00369", 920, 922),
    ("usk001-00370", 920, 922), ("usk001-00373", 920, 922), ("usk001-00380", 920, 922), ("usk001-00381", 920, 922),
    ("usk001-00382", 920, 922), ("usk001-00383", 920, 922), ("usk001-00395", 920, 922), ("usk001-00398", 919, 922),
    ("usk001-00400", 920, 922), ("usk001-00407", 920, 922), ("usk001-00476", 920, 922), ("usk001-00480", 919, 923),
    ("usk001-00614", 920, 922), ("usk001-00664", 919, 925), ("usk001-00720", 919, 925), ("usk001-00742", 923, 925),
    ("usk001-00745", 927, 925), ("usk001-00773", 919, 926), ("usk001-00819", 920, 928),
    ("dpm001-00468", 177, 1177), ("eyp003-00008", 993, 992), ("has003-00238", 1187, 1081), ("has003-00311", 808, 1008),
    ("usk001-00499", 323, 923), ("usk001-00750", 806, 896), ("usk001-00769", 920, 926), ("usk001-00805", 912, 915),
]
YEAR_SKIP_KEYS = {"expression", "evidence", "value_text", "description_original", "name_original"}
YEAR_UNIT = re.compile(r"\s*(akçe|guruş|kuruş|para|riyal|esedî|dirhem|kile|zira|vakıyye)", re.I)

# (record, field, item prefix): list items that carry no information (stray words from the model)
DROP_ITEMS = [
    ("eyp003-00093", "missing_information", "The translation contains an uncertain or mistranslated word"),
    ("ahi001-00281", "missing_information", "The edited Turkish rendering includes the phrase"),
    ("mah003-00009", "missing_information", "первый Arabic-origin record marker"),
]
# Cyrillic letters that look like Latin ones, typed by the model inside Latin words ('ibrа', 'indе')
HOMOGLYPHS = str.maketrans("аеорсхуіАЕОРСКМТНВ", "aeopcxyiAEOPCKMTHB")
MIXED = re.compile(r"\w*[a-zA-Zçğıöşüâîû][\w’']*")
CYR = re.compile(r"[\u0400-\u04ff]")

# (record, old flag prefix): model flags that only described the stray token, now fixed
DROP_FLAGS = [
    ("eyp003-00219", "Translation contains a non-English word"),
    ("mpm001-00521", "The phrase 'terek"),
    ("mpm001-00528", "One phrase in the evidence quote for e3/e8"),
    ("ksm059-00410", "The phrase 'alîle olup' is followed in the user-provided transcription by the token"),
    ("ahi001-00281", "The transcription contains the anomalous phrase"),
    ("ada001-00065", "The transcription appears to contain a stray non-Ottoman phrase"),
    ("bab151-00214", "A token '"),
    ("evk673-00106", "The English translation field includes the non-English word"),
    ("mah003-00044", "The transcription has 'on dok"),
]

# (record, event id, old key, new key)
ATTR_KEYS = [
    ("krt001-00042", None, "目的", "purpose"),
    ("rsm080-00262", None, "土地owner_knowledge_turkish", "landowner_knowledge_turkish"),
    ("ana001-00161", None, "credibility描述", "credibility_description"),
    ("evk673-00109", None, "代理_number", "proxy_number"),
    ("eyp082-00211", None, "petition为什么说", "petition_statement"),
    ("mah003-00103", None, "settlement_m工匠", "settlement_mutual_consent"),
    ("bab151-00397", "e4", "additional_victims", "inspection_party"),
    ("bab151-00397", "e4", "additional_victims_names", "inspection_party_names"),
]

CJK = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]")
ISTANBUL = re.compile(r"^(?:der[-‘']?al+iy+e|dersa[‘']?[âa]det|[âa]sit[âa]ne(?:-i (?:aliyye|sa[‘']?[âa]det))?|[İIi]sl[âa]mbol)", re.I)
# endings the model copied from the running text (case + 1st-person possessive of imperial orders)
ENDING = re.compile(r"(?:’|')?(?:imden|imde|ime|im|mden|meden|me|m)?(?:’|')?(?:ye|yi|de|den|da|dan|e|a)?$")


def canonical_istanbul(name: str) -> str | None:
    m = ISTANBUL.match(name.strip())
    if not m:
        return None
    rest = name.strip()[m.end():]
    if rest and not ENDING.fullmatch(rest):
        return None  # longer phrase (a market, a street): leave as written
    base = m.group(0)
    return base


def walk(o):
    if isinstance(o, dict):
        for k, v in o.items():
            if isinstance(v, str):
                yield o, k
            else:
                yield from walk(v)
    elif isinstance(o, list):
        for i, v in enumerate(o):
            if isinstance(v, str):
                yield o, i
            else:
                yield from walk(v)


def note(x, msg):
    tag = "curation: " + msg
    if tag not in x["record_ambiguity_flags"]:
        x["record_ambiguity_flags"].append(tag)


def load(rid):
    f = D / f"{rid}.json"
    return f, json.loads(f.read_text())


def save(f, d):
    d.setdefault("schema_repairs", [])
    if "manual_curation" not in d["schema_repairs"]:
        d["schema_repairs"].append("manual_curation")
    f.write_text(json.dumps(d, ensure_ascii=False))


def main():
    changed, missing = {}, []
    by_rec = {}
    for rid, old, new in TEXT:
        by_rec.setdefault(rid, []).append((old, new))
    for rid, pairs in by_rec.items():
        f, d = load(rid)
        x = d["extraction"]
        hits = 0
        for old, new in pairs:
            n = 0
            for obj, k in list(walk(x)):
                if old in obj[k]:
                    obj[k] = obj[k].replace(old, new)
                    n += 1
            if n == 0 and not any(new in obj[k] for obj, k in walk(x)):
                missing.append((rid, old))
            hits += n
        if hits:
            if rid in TEXT_NOTES:
                note(x, TEXT_NOTES[rid])
            if any(CJK.search(old) for old, _ in pairs):
                note(x, "stray non-Latin word(s) from the model replaced by hand")
            changed[rid] = changed.get(rid, 0) + hits
            save(f, d)
    for rid, prefix in DROP_FLAGS:
        f, d = load(rid)
        x = d["extraction"]
        flags = x["record_ambiguity_flags"]
        keep = [s for s in flags if not s.startswith(prefix)]
        if len(keep) != len(flags):
            x["record_ambiguity_flags"] = keep
            note(x, "removed model flag about a stray token that has been corrected")
            save(f, d)
            changed[rid] = changed.get(rid, 0) + 1
    for rid, eid, old, new in ATTR_KEYS:
        f, d = load(rid)
        x = d["extraction"]
        n = 0
        for e in x["events"]:
            if eid and e["event_id"] != eid:
                continue
            for a in e.get("attributes", []):
                if a["key"] == old:
                    a["key"] = new
                    n += 1
        if n:
            note(x, f"attribute key renamed to '{new}'" + ("" if CJK.search(old) else f" (was '{old}')"))
            save(f, d)
            changed[rid] = changed.get(rid, 0) + n
    for rid, fld, prefix in DROP_ITEMS:
        f, d = load(rid)
        x = d["extraction"]
        keep = [v for v in x.get(fld, []) if not v.startswith(prefix)]
        if len(keep) != len(x.get(fld, [])):
            x[fld] = keep
            note(x, f"removed a {fld} item that was a stray phrase from the model")
            save(f, d)
            changed[rid] = changed.get(rid, 0) + 1
    # Hijri years the model spelled out wrongly in its own text
    by_rec = {}
    for rid, wrong, right in YEARS:
        by_rec.setdefault(rid, []).append((wrong, right))
    for rid, fixes in by_rec.items():
        f, d = load(rid)
        x = d["extraction"]
        n = 0
        for wrong, right in fixes:
            rx = re.compile(rf"(?<![\d.,]){wrong}(?![\d]|[.,]\d)")
            for obj, k in list(walk(x)):
                if k in YEAR_SKIP_KEYS or obj[k].startswith("curation: "):
                    continue
                new = rx.sub(lambda m: m.group(0) if YEAR_UNIT.match(m.string, m.end()) else str(right), obj[k])
                if new != obj[k]:
                    obj[k] = new
                    n += 1
        if n:
            note(x, "Hijri year(s) in the model's text corrected to the year written in the source: "
                 + ", ".join(f"{w} -> {r}" for w, r in fixes))
            save(f, d)
            changed[rid] = changed.get(rid, 0) + n
    # Cyrillic look-alike letters inside Latin words
    for f in sorted(D.glob("*.json")):
        if not f.name.startswith(VOLS):
            continue
        d = json.loads(f.read_text())
        x = d.get("extraction")
        if not x:
            continue
        n = 0
        for obj, k in list(walk(x)):
            v = obj[k]
            if not CYR.search(v):
                continue
            new = MIXED.sub(lambda m: m.group(0).translate(HOMOGLYPHS) if CYR.search(m.group(0)) and not CYR.search(
                m.group(0).translate(HOMOGLYPHS)) else m.group(0), v)
            if new != v:
                obj[k] = new
                n += 1
        if n:
            note(x, "Cyrillic look-alike letters typed by the model inside Latin words replaced")
            save(f, d)
            changed[f.stem] = changed.get(f.stem, 0) + n
    # amounts
    for rid, eid, idx, upd, msg in AMOUNTS:
        f, d = load(rid)
        x = d["extraction"]
        a = next(e for e in x["events"] if e["event_id"] == eid)["amounts"][idx]
        if any(a.get(k) != v for k, v in upd.items()):
            a.update(upd)
            note(x, f"{eid} amount {idx}: {msg}")
            save(f, d)
            changed[rid] = changed.get(rid, 0) + 1
    for rid, eid, texts, msg in DROP_AMOUNTS:
        f, d = load(rid)
        x = d["extraction"]
        e = next(e for e in x["events"] if e["event_id"] == eid)
        if any(a.get("value_text") in texts for a in e["amounts"]):
            keep = [i for i, a in enumerate(e["amounts"]) if a.get("value_text") not in texts]
            remap = {old: new for new, old in enumerate(keep)}
            e["amounts"] = [e["amounts"][i] for i in keep]
            for a in e["amounts"]:
                if a.get("equivalent_to_index") is not None:
                    a["equivalent_to_index"] = remap.get(a["equivalent_to_index"])
            for s_ in e.get("assets", []):
                if s_.get("value_amount_index") is not None:
                    s_["value_amount_index"] = remap.get(s_["value_amount_index"])
            note(x, f"{eid}: amount removed: {msg}")
            save(f, d)
            changed[rid] = changed.get(rid, 0) + 1
    # single-field fixes
    f, d = load("mah003-00126")
    for dt in d["extraction"]["dates"]:
        if dt["expression"] == "Fî 29 Ra sene [12]74" and dt["hijri_month"] == 9:
            dt["hijri_month"] = 3
            dt["note"] = "Registration date; 'Ra' is the standard abbreviation of Rebî‘ülevvel."
            note(d["extraction"], TEXT_NOTES["mah003-00126"])
            save(f, d)
            changed["mah003-00126"] = changed.get("mah003-00126", 0) + 1
    f, d = load("evk673-00058")
    e1 = d["extraction"]["events"][0]
    if e1["category"] == "religious_conversion":
        e1["category"] = "civil_justice"
        e1["secondary_categories"] = ["inheritance_wealth"]
        note(d["extraction"], "e1 category religious_conversion -> civil_justice (a claim of legal majority, no conversion)")
        save(f, d)
        changed["evk673-00058"] = changed.get("evk673-00058", 0) + 1
    # event types: stray spaces / capitals / spaces inside ('  Appointment of agent' -> 'appointment_of_agent')
    for f in sorted(D.glob("*.json")):
        if not f.name.startswith(VOLS):
            continue
        d = json.loads(f.read_text())
        x = d.get("extraction")
        if not x:
            continue
        fixed = []
        for e in x.get("events", []):
            for i, s_ in enumerate(e.get("assets", [])):
                j = s_.get("value_amount_index")
                if j is not None and not (0 <= j < len(e.get("amounts", []))):
                    s_["value_amount_index"] = None
                    fixed.append(f"{e['event_id']} asset {i} value reference {j} removed (no such amount)")
            t = e.get("event_type") or ""
            n = re.sub(r"[\s\-]+", "_", t.replace("İ", "i").strip().lower()).strip("_")
            if n != t:
                fixed.append(f"{e['event_id']} '{t}' -> '{n}'")
                e["event_type"] = n
        src = None
        for p in x.get("persons", []):
            vals = p.get("religion_or_status_explicit") or []
            bad = [v for v in vals if "?" in v or re.search(r"\bno\b|\bnot\b", v)]
            if bad:
                p["religion_or_status_explicit"] = [v for v in vals if v not in bad]
                fixed.append(f"{p['person_id']} uncertain/negated status values removed {bad}")
            for fld, flag in (("gender_evidence", "gender_explicit"), ("status_evidence", "religion_or_status_explicit")):
                ev = p.get(fld) or ""
                if not p.get(flag) or not ev:
                    continue
                if src is None:
                    src = fold(SOURCES()[f.stem])
                if supported(ev, src):
                    continue
                quotes = re.findall(r"[“\"]([^”\"]{3,})[”\"]", ev)
                if quotes and all(supported(q, src) for q in quotes):
                    p[fld] = " | ".join(quotes)
                    fixed.append(f"{p['person_id']} {fld} reduced to the verbatim quote(s)")
        if fixed:
            note(x, "tidied: " + "; ".join(fixed))
            save(f, d)
            changed[f.stem] = changed.get(f.stem, 0) + len(fixed)
    # Istanbul names
    renamed = {}
    for f in sorted(D.glob("*.json")):
        if not f.name.startswith(VOLS):
            continue
        d = json.loads(f.read_text())
        x = d.get("extraction")
        if not x:
            continue
        msgs = []
        for p in x.get("places", []):
            if p["place_type"] != "city":
                continue
            canon = canonical_istanbul(p["name_original"])
            if not canon:
                continue
            if canon != p["name_original"]:
                msgs.append(f"{p['place_id']} '{p['name_original']}' -> '{canon}'")
                renamed[p["name_original"]] = canon
                p["name_original"] = canon
            if not p.get("modern_name") or p["modern_name"] == "Istanbul":
                p["modern_name"], p["modern_country"] = "İstanbul", "Türkiye"
                msgs.append(f"{p['place_id']} modern name set to İstanbul")
        if msgs:
            note(x, "Istanbul place name(s) normalised: " + "; ".join(msgs))
            save(f, d)
            changed[f.stem] = changed.get(f.stem, 0) + len(msgs)
    print(f"records changed: {len(changed)}")
    for k, v in sorted(renamed.items()):
        print(f"  {k} -> {v}")
    if missing:
        print("NOT FOUND (check):", missing)


if __name__ == "__main__":
    main()
