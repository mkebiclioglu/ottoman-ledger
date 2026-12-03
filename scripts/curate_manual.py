"""Hand corrections across released registers (no API calls). Idempotent.

1. Non-Latin tokens that Hy4 Flash let slip into English/Turkish fields (Chinese, Japanese, Korean, Thai,
   Arabic-script and Cyrillic words such as '代理' for 'agent' or 'يومي' for 'yevmî'); each replaced by hand
   with the intended word, checked against the transcription where the meaning was not obvious.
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
VOLS = ("usk084", "usk403", "usk051", "usk026", "usk005", "usk017", "glt580", "usk014", "bsk002", "usk002", "usk009", "eyp182", "glt007", "usk056", "eyp082", "bab151", "ada001", "ist147", "ana001", "mah003", "evk673", "has010", "blt001", "evm001", "rsm080", "bsk063", "ahi001", "krt001", "ksm059", "tph002", "usk001", "dpm001", "mpm001", "glt005", "eyp003", "has003")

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
    # v0.6 registers
    ("bsk002-00054", "creditor,或者 other party", "creditor, or other party"),
    ("bsk002-00082", "I sold to theนี้cause of this document, the pride", "I sold to the pride"),
    ("bsk002-00085", "its附属 and appendages", "its dependencies and appendages"),
    ("bsk002-00126", "beyond她们 being", "beyond their being"),
    ("bsk002-00171", "özel征收larına bağlı", "havâss topraklarına bağlı"),
    ("bsk002-00171", "its附属 and appurtenances", "its dependencies and appurtenances"),
    ("bsk002-00172", "its附属 and appurtenances", "its dependencies and appurtenances"),
    ("bsk002-00251", "Sarıyar,附属 to the imperial", "Sarıyar, attached to the imperial"),
    ("bsk002-00251", "its附属 and appurtenances", "its dependencies and appurtenances"),
    ("bsk002-00254", "its附属 and appurtenances", "its dependencies and appurtenances"),
    ("bsk002-00329", "güzel imzasıyla,该车?[1] bundan", "güzel imzasıyla, bundan"),
    ("bsk002-00363", "Bu这样的oldu", "Bu böyle oldu"),
    ("bsk002-00390", "Sicil书写の形 şöyledir", "Sicilin yazılış şekli şöyledir"),
    ("bsk002-00407", "空白/illegible", "blank/illegible"),
    ("bsk002-00488", "its附属 and appendages", "its dependencies and appendages"),
    ("bsk002-00567", "appurtenances and附属 to Behram", "appurtenances and dependencies to Behram"),
    ("bsk002-00581", "Sicil书写の形 şöyledir", "Sicilin yazılış şekli şöyledir"),
    ("bsk002-00601", "elliş beş müdre", "elli beş müdre"),
    ("bsk002-00624", "the转录 does not", "the transcription does not"),
    ("bsk002-00635", "pazar黑夜 silahla", "pazar gecesi silahla"),
    ("usk002-00010", "establishment of his代理ship from", "establishment of his agency from"),
    ("usk002-00010", "the代理ship of the", "the agency of the"),
    ("usk002-00092", "No具体的 statement", "No specific statement"),
    ("usk002-00209", "proving his代理ship in", "proving his agency in"),
    ("usk002-00253", "No个人 names", "No personal names"),
    ("usk002-00280", "acz之后, mezkûr", "aczinden sonra, mezkûr"),
    ("usk002-00359", "heading现代 Turkish", "heading in modern Turkish"),
    ("usk002-00377", "925 yılı aylarından写作 tarihinde yazıldı", "925 yılı aylarından olan tarihte yazıldı"),
    ("usk002-00468", "a租赁/kiralama", "a lease/kiralama"),
    ("usk002-00500", "Benim历史 dönemimde", "Benim dönemimde"),
    ("usk002-00547", "ücreti名目/cihetinden", "ücreti cihetinden"),
    ("usk002-00615", "her代理 (legal agent)", "her proxy (legal agent)"),
    ("usk002-00617", "The роль and", "The role and"),
    ("usk002-00633", "the缺损/blank", "the gap/blank"),
    ("usk002-00642", "kabul若 açıklaması", "kabul açıklaması"),
    ("usk002-00664", "exact兽医 meaning", "exact meaning"),
    ("usk002-00850", "ي precious?", "yevmî ikişer akçe"),
    ("usk002-00864", "meclis前に güveysi", "mecliste güveysi"),
    ("usk009-00018", "its附属 and appurtenances", "its dependencies and appurtenances"),
    ("usk009-00108", "his代理 appointment", "his proxy appointment"),
    ("usk009-00119", "The语法 phrase", "The grammatical phrase"),
    ("usk009-00201", "Frenk,列举 edilen ırgatlar", "Frenk, sayılan ırgatlar"),
    ("usk009-00253", "the代理 (agent)", "the proxy (agent)"),
    ("usk009-00253", "[confirmed as]代理;", "[confirmed as] proxy;"),
    ("usk009-00364", "lawful,官方ally authorized", "lawful, officially authorized"),
    ("usk009-00520", "no份额 fraction", "no share fraction"),
    ("usk009-00593", "The prior原因/date", "The prior cause/date"),
    ("usk009-00677", "Mesele业务的 şekli", "Meselenin şekli"),
    ("usk009-00803", "编辑器标题 says", "The editor's heading says"),
    ("usk009-00841", "The空白 in", "The blank in"),
    ("usk009-00859", "paid或 was", "paid or was"),
    ("usk009-00955", "anne从 oluşan", "anneden oluşan"),
    ("usk009-01017", "price or补偿 amount", "price or compensation amount"),
    ("usk005-00040", "purport of the记忆 of the letters", "purport of the letters"),
    ("usk005-00042", "maksadıyla确定了; cevap", "maksadıyla; cevap"),
    ("usk005-00126", "The phrase读完 'altı yüz", "The phrase 'altı yüz"),
    ("usk005-00168", "the代理 (legal agent)", "the proxy (legal agent)"),
    ("usk005-00171", "The实处 form of", "The actual form of"),
    ("usk005-00266", "ölüленmiş kişinin", "ölmüş kişinin"),
    ("usk005-00339", "white粗 woollen", "white coarse woollen"),
    ("usk005-00459", "Şâhidûnü’l-mezkûrûn.写 Hattın", "Şâhidûnü’l-mezkûrûn. Hattın"),
    ("usk005-00672", "legal代理 (vekîl-i", "legal proxy (vekîl-i"),
    # Arabic script typed by the model (the transcription is in Latin letters throughout)
    ("eyp082-00202", "sale_with_right_of_redemption_istigلال", "sale_with_right_of_redemption_istiglal"),
    ("bab151-00216", "tesellüm ve kabûل", "tesellüm ve kabûl"),
    ("bab151-00264", "يومي her birine ikişer para", "yevmî her birine ikişer para"),
    ("ist147-00127", "Mahkemesi’nden huzûر. Fî 29", "Mahkemesi’nden huzûr. Fî 29"),
    ("has010-00098", "bey‘-i bâtt-ı sahîh-i ش? No—use exact: bey‘-i bâtt-ı sahîh-i şer‘î ختم? correct: bey‘-i bâtt-ı sahîh-i şer‘î",
     "bey‘-i bâtt-ı sahîh-i şer‘î"),
    ("rsm080-00174", "istigلال_sale_with_redemption", "istiglal_sale_with_redemption"),
    ("rsm080-00251", "iki bin iki yüz otاز bir akçe", "iki bin iki yüz otuz bir akçe"),
    ("rsm080-00281", "هادئ/phrase ‘râfi‘a-i", "the phrase ‘râfi‘a-i"),
    ("bsk063-00024", "birer سورة Nebe‘", "birer Nebe‘ sûresi"),
    ("bsk063-00163", "bî-vech-i شر‘î", "bî-vech-i şer‘î"),
    ("ahi001-00323", "سادس و عشرين / sâdis ve’l-ışrîn", "sâdis ve’l-ışrîn"),
    ("krt001-00398", "فِي هذه السنة المباركة", "işbu sene-i mübârekede"),
    ("tph002-00483", "hazır olduğu yerdeوظلم? getirterek", "hazır ettirerek"),
    ("mpm001-00509", "imzalayan,تبâ-lehû ve", "imzalayan, tûbâ-lehû ve"),
    ("has003-00173", "the initial 'م Ez' / 'mezbûr Ali' wording", "the initial wording"),
    ("has003-00207", "sale_with_lease_back_istigلال", "sale_with_lease_back_istiglal"),
    ("has003-00207", "lease_back_istigلال", "lease_back_istiglal"),
    ("usk014-00039", "زوجه?/zevcete’l-med‘uvve", "zevcete’l-med‘uvve"),
    ("usk026-00687", "فî 17 şehri", "Fî 17 şehri"),
    ("usk026-00933", "يومي iki akçe", "yevmî iki akçe"),
    ("usk026-00954", "يەvmى ايكى آقچه", "yevmî iki akçe"),
    ("usk002-00799", "من merhûm İbrahim", "merhûm İbrahim"),
    ("usk005-00452", "يومي iki akçe", "yevmî iki akçe"),
    ("usk005-00453", "يومي iki [akçe]", "yevmî iki [akçe]"),
    ("usk005-00526", "يومي iki akçe", "yevmî iki akçe"),
    ("usk005-00474", "iki bin iki يک yüz", "iki bin iki yüz"),
    ("usk005-00474", "iki bin altı يک yüz", "iki bin altı yüz"),
    ("glt580-00130", "مرسوم", "mersûm"),
    ("usk084-00028", "in his保管 as a trust", "in his keeping as a trust"),
    ("usk084-00030", "ot三十", "otuz"),
    ("usk084-00119", "bin akçe确定的 ve alınmış", "bin akçe belirlenmiş ve alınmış"),
    ("usk084-00271", "its附属 and appurtenances", "its dependencies and appurtenances"),
    ("usk084-00346", "يومي ikişer akçe", "yevmî ikişer akçe"),
    ("usk084-00376", "A租赁 transaction", "A lease transaction"),
    ("usk084-00439", "açıkça认可 edip şöyle", "açıkça kabul edip şöyle"),
    ("usk084-00475", "for the下述 matter on", "for the following matter on"),
    ("usk084-00660", "a二十-six-zirâ‘", "a twenty-six-zirâ‘"),
    ("usk084-00710", "the deceased.正当 ve trustworthy", "the deceased. Upright and trustworthy"),
    ("usk084-00756", "The舌 / handwriting", "The handwriting"),
    ("usk084-00769", "'bintey Yusuf'; ہ10 is created", "'bintey Yusuf'; h10 is created"),
    ("usk084-00805", "Celal’ın作为 bakkal olmadığı", "Celal’ın bakkal olmadığı"),
    ("usk084-00812", "The分担 of the 36,000", "The division of the 36,000"),
    ("usk084-00891", "The 형태/measure", "The form/measure"),
    ("usk084-00905", "kefîl oldu. Bu情况进行 ve mezkûr", "kefîl oldu. Bu durum üzerine mezkûr"),
    ("usk084-00922", "kerem ve güzel双人{S}/ şekilleri", "kerem ve güzel şekilleri"),
    ("usk084-00922", "sözüme斋 bağlı olsun", "sözüme bağlı olsun"),
    ("usk084-00983", "No数量的 detail is", "No quantitative detail is"),
    ("usk084-01018", "sâbit oldukdan之后 equals source:", "sâbit oldukdan sonra:"),
    ("usk084-01024", "a total of三十 akçe", "a total of thirty akçe"),
    ("usk084-01035", "whose代理 (legal agency)", "whose proxy (legal agency)"),
    ("usk084-01046", "çalıştırmayı允许 etmeyesiz", "çalıştırmaya izin vermeyesiz"),
    ("usk084-01046", "çalıştırmayı允许 etmemesini", "çalıştırmaya izin vermemesini"),
    ("usk084-01135", "with specified组成部分 in Hâcce", "with specified components in Hâcce"),
    ("usk084-01183", "Kadıköy附属 to the aforesaid", "Kadıköy attached to the aforesaid"),
    ("usk403-00016", "The wording and做出 party of", "The wording and acting party of"),
    ("usk403-00064", "His侍 Kapıkethudâsı", "His Kapıkethudâsı"),
    ("usk403-00025", "mahallelер arasında", "mahalleler arasında"),
    ("usk403-00141", "The二十三/final report", "The final report"),
    ("usk403-00189", "The债权 creditors", "The creditors"),
    ("usk403-00196", "The exact kaza官/estate-division official", "The exact estate-division official"),
    ("usk403-00415", "ikindi之后 Göksu", "ikindiden sonra Göksu"),
    ("usk051-00135", "first-person话语 uses", "first-person speech uses"),
    ("usk051-00177", "the zealous之间的距离 zâbit", "the zealous zâbit"),
    ("usk051-00205", "No explicit宗教/status marker", "No explicit religion/status marker"),
    ("usk051-00343", "the代理 (agent)", "the proxy (agent)"),
    ("usk051-00343", "whose代理 (agency)", "whose proxy (agency)"),
    ("usk051-00488", "مblağ-ı mezbûra", "meblağ-ı mezbûra"),
    ("usk051-00538", "the细则 of the resulting", "the details of the resulting"),
    ("usk051-00568", "Kadı,附属 to Üsküdar", "Kadı, attached to Üsküdar"),
    ("usk051-00591", "tilâvetine,她的 her cüz", "tilâvetine, her cüz"),
    ("usk051-00691", "The填空 in 'Pîr", "The gap in 'Pîr"),
    ("usk051-00731", "no独立 calendar", "no independent calendar"),
    ("usk051-00744", "eşyalarımı作为 esaseten", "eşyalarımı esaseten"),
    ("usk026-00048", "尺度/area of", "Measure/area of"),
    # the term runs through 971 ('sene ihdâ ve seb‘îne ... Muharremi’nin ibtidâsından'); the record itself is dated 970
    ("usk026-00098", "970 yılı Muharrem’inin başından", "971 yılı Muharrem’inin başından"),
    ("usk026-00098", "Muharram of the year 970 to the end", "Muharram of the year 971 to the end"),
    ("usk026-00068", "senin或 ortak", "senin veya ortak"),
    ("usk026-00226", "bulunarak两 filori", "bulunarak iki filori"),
    ("usk026-00282", "his代理 [agent]", "his proxy [agent]"),
    ("usk026-00644", "sharia代理 (legal agency)", "sharia proxy (legal agency)"),
    ("usk026-00787", "Karıм olan", "Karım olan"),
    ("usk026-00916", "a完成 sale event", "a completed sale event"),
    ("usk026-00952", "and逃跑 [runaway", "and flight [runaway"),
    ("usk026-00977", "询问 Muslims asked about right of settlement", "Muslims asked about right of settlement"),
    ("usk026-01029", "talebiyle ve规定了的方式 sicil kaydı", "talebiyle ve usulüne uygun biçimde sicil kaydı"),
    ("usk017-00046", "term起点 expression", "term starting-point expression"),
    ("usk017-00723", "doksan altı yüz [956] yılının", "dokuz yüz altmış iki [962] yılının"),
    # 'sene hamse ve sitte yılları' = [95]5 and [95]6 (the model wrote 956 and 957; an earlier pass made it 955 and 955)
    ("usk017-00406", "955 ve 955 yıllar", "955 ve 956 yıllar"),
    ("usk017-00406", "955 and 955", "955 and 956"),
    ("usk017-00723", "the year nine hundred and sixty [956]", "the year nine hundred and sixty-two [962]"),
    ("eyp182-00708", "the year two hundred and sixty-four [1164]", "the year one thousand one hundred and sixty-two [1162]"),
    ("usk017-00078", "diye 메şhur", "diye meşhur"),
    ("usk017-00093", "The关系 between", "The relationship between"),
    ("usk017-00167", "denied it;三名 witnesses", "denied it; three witnesses"),
    ("usk017-00303", "身份/role of", "Identity/role of"),
    ("usk017-00429", "the编辑器 heading", "the editor's heading"),
    ("usk017-00487", "燕Eminelerin", "Eminelerin"),
    ("usk017-00522", "the转录 is the editors'", "the transcription is the editors'"),
    ("usk017-00542", "The creditor面对面 confirmed", "The creditor confirmed face to face"),
    ("usk017-00626", "of the月份 Saferi’l-muzaffer", "of the month Saferi’l-muzaffer"),
    ("usk017-00662", "身份/status of", "Identity/status of"),
    ("usk017-00664", "the事件 was written", "the record was written"),
    ("glt580-00021", "one片 i‘lâm", "one i‘lâm"),
    ("glt580-00112", "His公正 presence", "His just presence"),
    ("glt580-00166", "The调用函数 ücret-i", "The ücret-i"),
    ("glt580-00233", "上行_report", "report_to_higher_authority"),
    ("glt580-00297", "old鱼-house", "old fish-house"),
    ("glt580-00346", "in the录 account", "in the recorded account"),
    ("glt580-00358", "The尉 text", "The text"),
    ("glt580-00379", "by代理 (as agent)", "by proxy (as agent)"),
    ("glt580-00432", "your高 presence", "your high presence"),
    ("glt580-00449", "by代理 (as agent)", "by proxy (as agent)"),
    ("glt580-00460", "rendered as месяц abbreviation", "rendered as month abbreviation"),
    ("glt580-00463", "further无-proof interference", "further unproven interference"),
    ("glt580-00484", "huzurunda,名 mezbûr", "huzurunda, mezbûr"),
    ("glt580-00505", "de同样 hâlis", "de aynı şekilde hâlis"),
    ("glt580-00534", "defter后 ayrıntısı", "defterde ayrıntısı"),
    ("glt580-00537", "padişah写 hatt-ı hümâyûn ile", "hatt-ı hümâyûn ile"),
    ("glt580-00537", "translation rendering of 'padişah写 hatt-ı hümâyûn' uncertain because of an apparent stray character in the transcription",
     "'bâ-hatt-ı hümâyûn' = by imperial rescript"),
    ("glt580-00537", "by代理 and by the", "by proxy and by the"),
    ("glt580-00562", "its附属 Armenians", "its dependent Armenians"),
    ("glt580-00620", "is穆harrem", "is Muharrem"),
    ("glt580-00651", "meclis中可以归类为 hazır olmayan", "mecliste hazır olmayan"),
    ("glt580-00687", "The褶 location", "The location"),
    ("usk014-00067", "土地_transfer_for_hakk_karar", "land_transfer_for_hakk_karar"),
    ("usk014-00637", "piece of明确 described", "piece of explicitly described"),
    ("eyp182-00058", "the尊 bostancıbaşı", "the honourable bostancıbaşı"),
    ("eyp182-00383", "petition关于_tax_share_dispute", "petition_about_tax_share_dispute"),
    ("eyp182-00245", "by virtue of代理ship.", "by virtue of agency."),
    ("eyp182-00248", "the中介 (through", "the intermediary (through"),
    ("eyp182-00289", "the实 Istanbul judge", "the Istanbul judge"),
    ("eyp182-00303", "the权威 holder", "the authority holder"),
    ("eyp182-00333", "The转录 states", "The transcription states"),
    ("eyp182-00347", "şerefле", "şerefle"),
    ("eyp182-00371", "olduğu形式的 ifadesiyle", "olduğu şeklindeki ifadesiyle"),
    ("eyp182-00396", "the代理人 [agent]", "the proxy [agent]"),
    ("eyp182-00396", "or医疗/ medical", "or medical"),
    ("eyp182-00402", "sahibinin高并发 emrindedir", "sahibinin emrindedir"),
    ("eyp182-00438", "No具体 punishment", "No specific punishment"),
    ("eyp182-00454", "No estos or价格 is stated", "No price is stated"),
    ("eyp182-00568", "to三十 zirâ‘", "to thirty zirâ‘"),
    ("eyp182-00617", "The exact分配 between", "The exact distribution between"),
    ("eyp182-00630", "the事实 of the wounding", "the fact of the wounding"),
    ("eyp182-00765", "olduğu公式 ile sona erer", "olduğu şekilde sona erer"),
    ("eyp182-00812", " дня not stated", " day not stated"),
    ("eyp182-00874", "that六十-eight guruş", "that sixty-eight guruş"),
    ("eyp182-00894", "(judeциальный rapor)", "(mahkeme raporu)"),
    ("eyp182-01006", "Veli's酸奶-selling", "Veli's yoghurt-selling"),
    ("eyp182-01051", "No以及其他 non-instrumental", "No other non-instrumental"),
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
    ("usk084-00052", "e5", 1, {"value": 1660.0}, "'her ayda bin altı yüz altmış akçe' = 1660 (was 1666)"),
    ("usk084-00230", "e1", 0, {"value_text": "bin sekiz yüz otuz akçe"}, "quote as in the source"),
    ("usk084-00230", "e4", 0, {"value_text": "bin sekiz yüz otuz akçe"}, "quote as in the source"),
    ("usk084-00306", "e4", 0, {"value": 26.0, "value_text": "yirmi altı altın"}, "'yirmi altı altın' = 26 (model read 20)"),
    ("usk084-00564", "e1", 0, {"value": 86.0, "value_text": "seksen altı altınım"}, "'seksen altı altınım' = 86 (model read 80)"),
    ("usk084-00564", "e6", 0, {"value": 86.0, "value_text": "seksen altı altın"}, "'seksen altı altın' = 86 (model read 80)"),
    ("usk084-00686", "e3", 0, {"value_text": "on bir bin akçede"}, "quote as in the source (11,000)"),
    ("usk084-00724", "e2", 0, {"value": 756.0, "value_text": "yedi yüz elli altı altınım"}, "'yedi yüz elli altı altınım' = 756 (model read 750)"),
    ("usk084-00817", "e2", 0, {"value_text": "ellisin"}, "quote as in the source"),
    ("usk084-00817", "e3", 0, {"value_text": "ellisin"}, "quote as in the source"),
    ("usk084-00817", "e4", 0, {"value_text": "ellisin"}, "quote as in the source"),
    ("usk084-00820", "e1", 0, {"value_text": "altmış altı altına"}, "quote as in the source (66)"),
    ("usk084-01014", "e1", 0, {"value": 120.0}, "'yüz yirmi yük akçe' = 120 yük (unit yük; was 120000)"),
    ("usk084-01014", "e2", 0, {"value": 12.0}, "'on iki yük akçe' = 12 yük (unit yük; was 12000)"),
    ("usk403-00015", "e4", 0, {"value_text": "elli guruşu"}, "quote as in the source"),
    ("usk403-00142", "e1", 0, {"value": 161.0}, "'beher mâh yüz altmış birer para' = 161 para a month (was 160)"),
    ("usk403-00249", "e3", 0, {"value_text": "üç bin altı yüz otuz akçe"}, "quote as in the source"),
    ("usk403-00353", "e3", 0, {"value": 38025.0}, "'otuz sekiz bin yirmi beş akçelik' = 38,025 (was 38,125)"),
    ("usk403-00357", "e1", 0, {"value_text": "iki yüz kırk akçe"}, "quote as in the source"),
    ("usk403-00369", "e2", 1, {"value_text": "on bir guruş kıymetli"}, "quote as in the source (the musket's value, 11 guruş)"),
    ("usk051-00055", "e1", 0, {"value_text": "yüz ellişer"}, "quote as in the source (150 a kulaç)"),
    ("usk051-00203", "e1", 0, {"value_text": "karz cihetinden kırk"}, "quote as in the source"),
    ("usk051-00278", "e1", 1, {"value_text": "yüz kırk akçe"}, "quote as in the source"),
    ("usk051-00348", "e1", 0, {"value_text": "seksen altı altına"}, "quote as in the source (86)"),
    ("usk051-00385", "e1", 0, {"value_text": "elli beş akçeye"}, "quote as in the source (55 a sheep)"),
    ("usk051-00385", "e1", 1, {"value_text": "elli beş akçe hesâbı"}, "quote as in the source"),
    ("usk051-00583", "e1", 0, {"value_text": "on altı bin beş yüz otuz altı akçe"}, "quote as in the source"),
    ("usk026-00354", "e2", 0, {"value_text": "elli beş filoriye"}, "quote as in the source"),
    ("usk026-00354", "e2", 1, {"value_text": "elli beş filoriye"}, "quote as in the source"),
    ("usk026-00857", "e1", 2, {"value_text": "on altı altın"}, "quote as in the source (16)"),
    ("usk026-00945", "e3", 0, {"value_text": "yevmî iki akçe"}, "quote as in the source"),
    ("usk026-00949", "e4", 0, {"value_text": "yevmî iki akçe"}, "quote as in the source (the model wrote it in Arabic script)"),
    ("usk026-00956", "e3", 0, {"value_text": "yevmî iki akçe"}, "quote as in the source (the model wrote it in Arabic script)"),
    ("usk005-00303", "e2", 0, {"value_text": "yevmî ikişer akçe"}, "quote as in the source (the model's quote was garbled)"),
    ("usk005-00393", "e2", 0, {"value_text": "ikişer akçe"}, "quote as in the source (model wrote 'ikeşer')"),
    ("usk005-00416", "e2", 0, {"value_text": "ikişer akçe"}, "quote as in the source (model wrote 'ikeşer')"),
    ("usk005-00436", "e3", 0, {"value_text": "yevmî iki akçe"}, "quote as in the source (the model's quote was garbled)"),
    ("usk005-00571", "e3", 0, {"value_text": "yevmî iki akçe", "currency_original": "akçe", "currency_normalized": "akce"},
     "quote and currency as in the source (the model's quote was garbled)"),
    ("usk017-00221", "e1", 1, {"value": 3.25}, "'üç vakıyye yüz dirhem' = 3 + 100/400 vakıyye (was 3100)"),
    ("usk017-00518", "e1", 1, {"value_text": "elli aded koyun otuz ikişer akçeye"}, "quote filled in (50 sheep at 32 akçe = 1600)"),
    ("glt580-00129", "e1", 0, {"value_text": "elli bir buçuk guruş"}, "quote as in the source (51.5)"),
    ("glt580-00210", "e1", 0, {"value": 677.65}, "677 guruş 26 para = 677 + 26/40 (was 677.026)"),
    ("glt580-00210", "e3", 0, {"value": 677.65}, "677 guruş 26 para = 677 + 26/40 (was 677.026)"),
    ("glt580-00278", "e1", 0, {"value": 63.75}, "63 guruş 30 para = 63 + 30/40 (was 63.5)"),
    ("glt580-00343", "e5", 0, {"value_text": "yüz kırk guruş"}, "quote as in the source"),
    ("glt580-00411", "e5", 0, {"value": 50.0}, "'seksen [elli]': the editor corrects 80 to 50 (118 claimed, 68 admitted)"),
    ("glt580-00561", "e1", 2, {"value_text": "elli beş guruş"}, "quote as in the source"),
    ("glt580-00609", "e5", 0, {"value_text": "meblağ-ı mezkûr yüz altmış iki guruşu"}, "quote as in the source"),
    ("glt580-00665", "e4", 0, {"value_text": "semen-i mezkûr beş yüz guruşu"}, "quote as in the source"),
    ("glt580-00696", "e1", 1, {"value_text": "yüz kırk beş guruş"}, "quote as in the source"),
    ("usk014-00556", "e1", 0, {"value": 55000.0, "value_text": "elli beşer bin akçeye"},
     "'üç sene elli beşer bin akçeye cem‘an ... yüz altmış beş bin' = 55,000 a year (model read 'ellişer', 50,000)"),
    ("eyp182-00005", "e1", 1, {"value_text": "on beş guruş"}, "quote as in the source"),
    ("eyp182-00025", "e1", 0, {"value": 533.4167}, "533 guruş 50 akçe = 533 + 50/120 guruş (120 akçe to the guruş in 1741; was 533.5)"),
    ("eyp182-00025", "e1", 1, {"value": 272.4167}, "272 guruş 50 akçe = 272 + 50/120 guruş (was 272.5)"),
    ("eyp182-00025", "e3", 0, {"value": 272.4167}, "272 guruş 50 akçe = 272 + 50/120 guruş (was 272.5)"),
    ("eyp182-00088", "e5", 0, {"value_text": "on beş bin üç yüz otuz üç akçe"}, "quote as in the source ('otmaz' was a model typo)"),
    ("eyp182-00146", "e1", 4, {"value_text": "elli üç guruş"}, "quote as in the source"),
    ("eyp182-00174", "e1", 1, {"value_text": "yetmiş beş guruş"}, "quote as in the source"),
    ("eyp182-00191", "e3", 0, {"value_text": "on iki [21a] guruşu"}, "quote as in the source (12 guruş; the model quoted 'on guruş')"),
    ("eyp182-00225", "e1", 0, {"value": 55.0, "value_text": "elli beşer guruşa"}, "'senevî elli beşer guruşa' = 55 guruş a year (model read 'ellişer', 50)"),
    ("eyp182-00226", "e7", 0, {"value": 1.25}, "'bir zirâ‘ altı parmak' = 1 + 6/24 zirâ‘ (was 1.06)"),
    ("eyp182-00226", "e9", 0, {"value": 1.25}, "'bir zirâ‘ altı parmak' = 1 + 6/24 zirâ‘ (was 1.06)"),
    ("eyp182-00366", "e1", 0, {"value_text": "elli iki buçuk guruş"}, "quote as in the source (52.5)"),
    ("eyp182-00389", "e1", 1, {"value_text": "elli beş guruş bedel-i makbûza"}, "quote as in the source"),
    ("eyp182-00445", "e2", 0, {"value_text": "meblâğ-ı mezkûr yüz guruş"}, "quote as in the source"),
    ("eyp182-00572", "e1", 0, {"value_text": "elli üç guruş"}, "quote as in the source"),
    ("eyp182-00588", "e1", 1, {"value_text": "altı yüz doksan iki vakıyye"}, "quote as in the source"),
    ("eyp182-00693", "e10", 1, {"value_text": "üç bin yedi yüz elli dokuz akçe"}, "quote as in the source"),
    ("eyp182-00708", "e7", 4, {"value_text": "bin dört yüz otuz dokuz guruşa"}, "quote as in the source"),
    ("eyp182-00724", "e2", 1, {"value_text": "bir yük elli altı bin dört yüz on yedi akçe"}, "quote as in the source (value 156,417 was right)"),
    ("eyp182-01029", "e1", 1, {"value_text": "yüz kırk para"}, "quote as in the source"),
    ("usk009-00389", "e1", 1, {"value_text": "bin"}, "quote as in the source ('karz-ı hasenden bin cem‘an ...')"),
    ("usk009-00995", "e2", 0, {"value_text": "ikişer akçe"}, "quote as in the source (model wrote 'ikeşer')"),
    ("usk002-00606", "e1", 0, {"value": 1100.0}, "'güvegim Dimitri bin yüz' = 1100 akçe, as written (model gave 100)"),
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
    ("usk084-00474", "e5", ["birkaç yüz akçe"], "'birkaç yüz akçe' = several hundred akçe, not a number (the model gave 200)"),
    ("usk051-00584", "e3", ["kadîm akçesinden"], "'kadîmi akçesinden' names a source of money, not an amount; the model gave 0"),
    ("usk017-00127", "e3", ["cüz’î ve küllî bir mikdâr akçesin"], "'bir mikdâr akçe' = an unstated sum of money, not an amount of zero"),
    ("eyp182-00006", "e11", ["el-mecmûʻ altmış sekiz (...) yetmiş üç akçe"], "the total has a gap in the edition; the model gave 0"),
    ("usk009-00262", "e1", ["bir mikdâr akçe"], "'bir mikdâr akçe' = an unstated sum of money, not an amount of zero"),
    ("ist147-00007", "e1", ("sekizinci", "on dördüncü"), "room ordinals 'sekizinci', 'on dördüncü' are not quantities"),
    ("usk056-00047", "e4", ("birkaç bin akçe",), "'birkaç bin akçe' (several thousand) has no exact value; model had 3,000"),
    ("usk056-00047", "e5", ("birkaç bin akçe",), "'birkaç bin akçe' (several thousand) has no exact value; model had 3,000"),
    ("usk056-00339", "e1", ("bir mikdâr akçe",), "'bir mikdâr akçe' (some money) has no exact value; model had 0"),
]

# (record, model year, year in the text): the model spelled out a Hijri year wrongly in its English/Turkish
# text ('isneyn ve sittîn ve elf' as 1162, 'tis‘în ve elf' as 990). Each checked against the transcription;
# the date columns come from the parser and were already right. Verbatim quotes are never touched.
YEARS = [
    ("bsk002-00637", 969, 968), ("usk026-00609", 909, 902),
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
    # v0.6 registers (each: wrong year not used elsewhere in the record; parser year from the source wording)
    ("bsk002-00019", 964, 966),
    ("bsk002-00065", 964, 966),
    ("bsk002-00093", 964, 966),
    ("bsk002-00113", 964, 966),
    ("bsk002-00118", 964, 966),
    ("bsk002-00148", 964, 966),
    ("bsk002-00171", 960, 967),
    ("bsk002-00182", 919, 964),
    ("bsk002-00233", 969, 967),
    ("bsk002-00247", 960, 967),
    ("bsk002-00251", 959, 967),
    ("bsk002-00254", 963, 967),
    ("bsk002-00255", 969, 967),
    ("bsk002-00257", 969, 967),
    ("bsk002-00261", 969, 967),
    ("bsk002-00273", 969, 967),
    ("bsk002-00290", 969, 967),
    ("bsk002-00320", 969, 967),
    ("bsk002-00325", 969, 967),
    ("bsk002-00329", 969, 967),
    ("bsk002-00339", 969, 967),
    ("bsk002-00377", 969, 967),
    ("bsk002-00384", 969, 967),
    ("bsk002-00403", 959, 967),
    ("bsk002-00406", 969, 967),
    ("bsk002-00409", 969, 967),
    ("bsk002-00416", 969, 967),
    ("bsk002-00433", 969, 967),
    ("bsk002-00469", 961, 967),
    ("bsk002-00481", 969, 967),
    ("bsk002-00486", 969, 967),
    ("bsk002-00493", 969, 967),
    ("bsk002-00500", 969, 967),
    ("bsk002-00521", 960, 968),
    ("bsk002-00522", 969, 968),
    ("bsk002-00523", 969, 968),
    ("bsk002-00540", 969, 967),
    ("bsk002-00542", 969, 968),
    ("bsk002-00543", 969, 967),
    ("bsk002-00551", 959, 967),
    ("bsk002-00561", 969, 967),
    ("bsk002-00569", 959, 967),
    ("bsk002-00590", 969, 968),
    ("bsk002-00593", 969, 968),
    ("bsk002-00639", 960, 968),
    ("eyp182-00135", 1106, 1160),
    ("eyp182-00139", 1106, 1160),
    ("eyp182-00143", 1106, 1160),
    ("eyp182-00156", 1100, 1160),
    ("eyp182-00179", 1161, 1160),
    ("eyp182-00240", 1100, 1160),
    ("eyp182-00255", 1116, 1160),
    ("eyp182-00414", 1154, 1161),
    ("eyp182-00492", 1154, 1161),
    ("eyp182-00496", 1154, 1161),
    ("eyp182-00499", 1154, 1161),
    ("eyp182-00668", 1260, 1160),
    ("eyp182-00708", 1164, 1162),
    ("eyp182-00772", 1063, 1163),
    ("eyp182-00791", 1161, 1163),
    ("usk002-00208", 919, 920),
    ("usk002-00881", 929, 927),
    ("usk005-00155", 933, 931),
    ("usk005-00156", 932, 931),
    ("usk005-00175", 932, 931),
    ("usk005-00177", 932, 931),
    ("usk005-00282", 932, 931),
    ("usk005-00361", 939, 931),
    ("usk005-00366", 930, 931),
    ("usk005-00456", 930, 931),
    ("usk005-00476", 932, 931),
    ("usk005-00492", 930, 931),
    ("usk005-00535", 936, 934),
    ("usk005-00574", 939, 934),
    ("usk005-00626", 932, 931),
    ("usk009-00152", 939, 941),
    ("usk009-00198", 939, 941),
    ("usk009-00416", 939, 941),
    ("usk009-00476", 939, 941),
    ("usk009-00567", 940, 941),
    ("usk009-00586", 940, 942),
    ("usk009-00589", 940, 942),
    ("usk009-00590", 940, 942),
    ("usk009-00595", 940, 942),
    ("usk009-00599", 940, 942),
    ("usk009-00600", 940, 942),
    ("usk009-00601", 940, 942),
    ("usk009-00603", 940, 942),
    ("usk009-00607", 940, 942),
    ("usk009-00617", 940, 942),
    ("usk009-00622", 939, 942),
    ("usk009-00623", 940, 942),
    ("usk009-00625", 940, 942),
    ("usk009-00642", 940, 942),
    ("usk009-00644", 940, 942),
    ("usk009-00650", 940, 942),
    ("usk009-00651", 940, 942),
    ("usk009-00652", 940, 942),
    ("usk009-00665", 940, 942),
    ("usk009-00671", 940, 942),
    ("usk009-00675", 939, 942),
    ("usk009-00686", 940, 942),
    ("usk009-00699", 940, 942),
    ("usk009-00744", 940, 942),
    ("usk009-00760", 939, 942),
    ("usk009-00804", 940, 942),
    ("usk009-00816", 939, 942),
    ("usk009-00817", 939, 942),
    ("usk009-00822", 939, 942),
    ("usk009-00825", 940, 942),
    ("usk009-00834", 940, 942),
    ("usk009-00841", 940, 942),
    ("usk009-00843", 939, 942),
    ("usk009-00847", 940, 942),
    ("usk009-00850", 940, 942),
    ("usk009-00864", 940, 942),
    ("usk009-00865", 940, 942),
    ("usk009-00874", 940, 942),
    ("usk009-00880", 940, 942),
    ("usk009-00894", 940, 942),
    ("usk009-00895", 940, 942),
    ("usk009-00914", 940, 942),
    ("usk009-00920", 939, 942),
    ("usk009-00944", 939, 941),
    ("usk009-00953", 939, 942),
    ("usk009-00983", 939, 941),
    ("usk009-00988", 940, 941),
    ("usk009-00989", 940, 941),
    ("usk009-01004", 940, 941),
    ("usk009-01045", 939, 941),
    ("usk014-00383", 950, 954),
    ("usk017-00170", 950, 955),
    ("usk017-00360", 959, 957),
    ("usk017-00567", 950, 958),
    ("usk017-00662", 957, 958),
    ("usk017-00723", 956, 962),
    ("usk017-00725", 959, 952),
    ("usk017-00739", 960, 962),
    ("usk017-00801", 949, 946),
    ("usk026-00136", 919, 971),
    ("usk026-00517", 970, 971),
    ("usk026-00540", 970, 971),
    ("usk026-00572", 967, 976),
    ("usk026-00573", 970, 971),
    ("usk026-00574", 970, 971),
    ("usk026-00625", 970, 971),
    ("usk026-00765", 970, 971),
    ("usk026-00845", 970, 971),
    ("usk026-00848", 970, 971),
    ("usk026-00852", 970, 971),
    ("usk026-00854", 970, 971),
    ("usk026-00856", 970, 971),
    ("usk026-00857", 970, 971),
    ("usk026-00859", 970, 971),
    ("usk026-00985", 969, 971),
    ("usk026-00987", 970, 971),
    ("usk026-00989", 970, 971),
    ("usk026-00991", 969, 968),
    ("usk051-00218", 989, 987),
    ("usk051-00286", 989, 987),
    ("usk051-00321", 989, 988),
    ("usk051-00323", 900, 988),
    ("usk051-00392", 989, 988),
    ("usk051-00393", 987, 988),
    ("usk051-00419", 989, 988),
    ("usk051-00425", 989, 988),
    ("usk051-00439", 987, 988),
    ("usk051-00469", 989, 988),
    ("usk051-00480", 989, 988),
    ("usk051-00548", 989, 988),
    ("usk051-00554", 989, 988),
    ("usk051-00646", 987, 988),
    ("usk051-00648", 906, 986),
    ("usk051-00654", 987, 988),
    ("usk051-00665", 980, 988),
    ("usk051-00672", 989, 988),
    ("usk051-00674", 989, 988),
    ("usk051-00679", 980, 988),
    ("usk051-00731", 989, 988),
    ("usk051-00733", 989, 988),
    ("usk084-00238", 999, 989),
    ("usk084-00721", 992, 998),
    ("usk084-00834", 1101, 1001),
    ("usk084-00836", 1101, 1001),
    ("usk084-00897", 1101, 1001),
    ("usk084-00900", 989, 988),
    ("usk084-01015", 979, 978),
    ("usk084-01018", 999, 993),
    ("usk084-01034", 999, 998),
    ("usk084-01046", 999, 997),
    ("usk084-01049", 1000, 1001),
    ("usk084-01239", 1000, 1001),
    ("usk084-01304", 999, 998),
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
HOMOGLYPHS = str.maketrans("аеорсхуікАЕОРСКМТНВ", "aeopcxyikAEOPCKMTHB")
MIXED = re.compile(r"\w*[a-zA-Zçğıöşüâîû][\w’']*")
CYR = re.compile(r"[\u0400-\u04ff]")

# (record, old flag prefix): model flags that only described the stray token, now fixed
DROP_FLAGS = [
    ("usk084-00030", "The transcription reads 'ot"),
    ("bab151-00264", "The amount phrase is copied as 'يومي"),
    ("usk026-00956", "The Arabic/Persian phrase"),
    ("usk005-00474", "The transcription of two amount passages contains"),
    ("usk026-00570", "The transcription reads 'send"),
    ("usk005-00459", "The transcription contains the non-Ottoman editorial marker"),
    ("glt580-00537", "The apparent stray character in 'padişah"),
    ("eyp182-00568", "The English translation contains the Chinese character"),
    ("eyp182-00797", "The transcription contains 'üç kişi"),
    ("eyp182-00894", "The transcription contains 'judeц"),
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

# (record, old flag prefix): the same, for flags on an event
DROP_EVENT_FLAGS = [
    ("usk084-00030", "The transcription contains 'ot"),
    ("usk084-00346", "value_text contains OCR-like Arabic-script fragment"),
    ("usk026-00956", "The amount appears in the transcription as 'يَوْمِيِّ"),
    ("usk005-00474", "The evidence text uses the spelling"),
]

# (record, event id, old key, new key)
ATTR_KEYS = [
    ("krt001-00042", None, "目的", "purpose"),
    ("rsm080-00262", None, "土地owner_knowledge_turkish", "landowner_knowledge_turkish"),
    ("ana001-00161", None, "credibility描述", "credibility_description"),
    ("evk673-00109", None, "代理_number", "proxy_number"),
    ("eyp082-00211", None, "petition为什么说", "petition_statement"),
    ("mah003-00103", None, "settlement_m工匠", "settlement_mutual_consent"),
    ("bsk002-00522", None, "残余_right", "residual_right"),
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
    for rid, prefix in DROP_EVENT_FLAGS:
        f, d = load(rid)
        x = d["extraction"]
        n = 0
        for e in x["events"]:
            keep = [s_ for s_ in e.get("ambiguity_flags", []) if not s_.startswith(prefix)]
            n += len(e.get("ambiguity_flags", [])) - len(keep)
            e["ambiguity_flags"] = keep
        if n:
            note(x, "removed model flag about a stray token that has been corrected")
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
