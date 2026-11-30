"""Concepts du domaine et leurs libellés dans les 8 langues (+ écritures dialectales).

Ce fichier est la graine de l'ontologie (BF16). Il est converti en OWL/RDF par
semantic/ontology.py : chaque libellé devient un rdfs:label / skos:altLabel avec sa balise de
langue (BNF19). L'apprentissage automatique ajoute ensuite des libellés dans le graphe, sans
modifier ce fichier.

Clés de langue -> balises BCP 47 :
  fr, en, ar, de, tr ; tn -> aeb (tunisien, lettres arabes) ; tn_l -> aeb-Latn (arabizi) ;
  dz -> arq ; dz_l -> arq-Latn ; ly -> ayl ; ly_l -> ayl-Latn
"""

LANG_TAGS = {"fr": "fr", "en": "en", "ar": "ar", "de": "de", "tr": "tr", "tn": "aeb", "tn_l": "aeb-Latn",
             "dz": "arq", "dz_l": "arq-Latn", "ly": "ayl", "ly_l": "ayl-Latn"}

# Familles de concepts (section IV.5 du cahier des charges) -> classe OWL
FAMILIES = ["Lieu", "Lot", "SecteurActivite", "Commodite", "Demarche", "Incitation", "Organisme",
            "Projet", "ServiceAFI"]

# Organismes : site, rôle
ORGANISMES = {
    "AFI": {"url": "https://www.afi.nat.tn", "role": "Agence Foncière Industrielle : aménagement et vente des lots industriels",
            "labels": {"fr": ["AFI", "agence foncière industrielle"], "ar": ["الوكالة العقارية الصناعية"], "en": ["industrial land agency"],
                       "tn_l": ["afi", "el afi"], "de": ["AFI"], "tr": ["AFI"]}},
    "APII": {"url": "http://www.tunisieindustrie.nat.tn", "role": "Agence de Promotion de l'Industrie et de l'Innovation : déclaration des projets industriels et de services, avantages",
             "labels": {"fr": ["APII", "agence de promotion de l'industrie"], "ar": ["وكالة النهوض بالصناعة والتجديد"], "en": ["APII"], "tn_l": ["apii"], "de": ["APII"], "tr": ["APII"]}},
    "APIA": {"url": "https://www.apia.com.tn", "role": "Agence de Promotion des Investissements Agricoles : projets agricoles, de pêche et de première transformation",
             "labels": {"fr": ["APIA", "agence de promotion des investissements agricoles"], "ar": ["وكالة النهوض بالاستثمارات الفلاحية"], "en": ["APIA"], "tn_l": ["apia"], "de": ["APIA"], "tr": ["APIA"]}},
    "TIA": {"url": "https://www.tia.gov.tn", "role": "Tunisia Investment Authority : grands projets d'investissement et primes",
            "labels": {"fr": ["TIA", "instance tunisienne de l'investissement"], "ar": ["الهيئة التونسية للاستثمار"], "en": ["TIA", "tunisia investment authority"], "tn_l": ["tia"], "de": ["TIA"], "tr": ["TIA"]}},
    "FIPA": {"url": "https://www.investintunisia.tn", "role": "Agence de promotion de l'investissement extérieur : accueil des investisseurs étrangers",
             "labels": {"fr": ["FIPA", "investissement extérieur"], "ar": ["وكالة النهوض بالاستثمار الخارجي"], "en": ["FIPA", "foreign investment"], "de": ["FIPA", "Auslandsinvestition"], "tr": ["FIPA", "yabancı yatırım"]}},
    "INS": {"url": "https://www.ins.tn", "role": "Institut National de la Statistique",
            "labels": {"fr": ["INS", "institut national de la statistique"], "ar": ["المعهد الوطني للإحصاء"], "en": ["INS", "national statistics institute"]}},
    "SICAD": {"url": "http://www.sicad.gov.tn", "role": "Système d'information sur les formalités et les cahiers des charges administratifs",
              "labels": {"fr": ["SICAD", "formalités administratives"], "ar": ["منظومة الإعلام الإداري"], "en": ["SICAD"]}},
    "ANPE": {"url": "http://www.anpe.nat.tn", "role": "Agence Nationale de Protection de l'Environnement : étude d'impact",
             "labels": {"fr": ["ANPE", "étude d'impact", "environnement"], "ar": ["الوكالة الوطنية لحماية المحيط", "دراسة المؤثرات"], "en": ["ANPE", "environmental impact"], "de": ["Umweltverträglichkeit"], "tr": ["çevre etki"]}},
}

# Concepts : clé -> famille, libellés, relations éventuelles
CONCEPTS: dict[str, dict] = {
    # ----- Lot (la classe elle-même porte les libellés de « terrain ») -----
    "Lot": {"family": "Lot", "is_class": True, "labels": {
        "fr": ["lot", "terrain", "parcelle", "lot industriel", "terrain industriel", "foncier", "local"],
        "en": ["plot", "land", "lot", "parcel", "site", "industrial plot", "industrial land"],
        "ar": ["قطعة أرض", "أرض", "قطعة", "مقسم", "عقار صناعي", "قطعة صناعية"],
        "tn": ["قطعة", "تران", "أرض", "قطعة أرض"], "tn_l": ["9at3a", "9at3et ardh", "ardh", "terrain", "tran", "9ta3", "lot"],
        "dz": ["قطعة أرض", "تيران", "أرض"], "dz_l": ["terrain", "9et3a", "ard", "lard"],
        "ly": ["قطعة أرض", "أرض", "حوش"], "ly_l": ["ard", "9it3a", "terrain"],
        "de": ["Grundstück", "Grundstücke", "Parzelle", "Gelände", "Fläche", "Industriegrundstück"],
        "tr": ["arsa", "arazi", "parsel", "sanayi arsası", "yer"]}},
    "ZoneIndustrielle": {"family": "Lieu", "is_class": True, "labels": {
        "fr": ["zone industrielle", "zone", "zones", "ZI"], "en": ["industrial zone", "industrial area", "industrial park", "zone"],
        "ar": ["منطقة صناعية", "المنطقة الصناعية", "منطقة"], "tn": ["زونة", "منطقة صناعية"], "tn_l": ["zone", "zona", "mante9a sina3iya"],
        "dz_l": ["zone", "zona"], "ly_l": ["mante9a"], "de": ["Industriegebiet", "Industriezone", "Gewerbegebiet", "Zone"],
        "tr": ["sanayi bölgesi", "organize sanayi", "bölge"]}},
    "Gouvernorat": {"family": "Lieu", "is_class": True, "labels": {
        "fr": ["gouvernorat", "région", "wilaya"], "en": ["governorate", "region"], "ar": ["ولاية", "جهة"],
        "tn_l": ["wileya", "wilaya", "jiha"], "de": ["Gouvernement", "Region"], "tr": ["vilayet", "bölge", "ili"]}},
    "prix": {"family": "Lot", "kind": "attribut", "labels": {
        "fr": ["prix", "coût", "cout", "tarif", "combien", "dt/m2", "dinars"], "en": ["price", "cost", "how much", "rate"],
        "ar": ["سعر", "ثمن", "كلفة", "تكلفة", "الأسعار"], "tn": ["سوم", "قداش", "بقداش"], "tn_l": ["soum", "9adech", "b9adech", "as3ar", "flous"],
        "dz": ["شحال", "سومة"], "dz_l": ["chhal", "souma", "prix"], "ly": ["قداه", "سعر"], "ly_l": ["gadeh", "kadeh", "as3ar", "s3ar"],
        "de": ["Preis", "Preise", "kostet", "Kosten", "wie viel"], "tr": ["fiyat", "fiyatı", "fiyatlar", "ne kadar", "maliyet", "kaç para"]}},
    "superficie": {"family": "Lot", "kind": "attribut", "labels": {
        "fr": ["superficie", "surface", "m2", "mètres carrés", "hectare", "taille"], "en": ["area", "size", "square meters", "sqm", "surface"],
        "ar": ["مساحة", "متر مربع", "هكتار"], "tn": ["متر", "مساحة"], "tn_l": ["metre", "mitre", "mtar", "mse7a", "masa7a"],
        "dz_l": ["metre", "mtar"], "ly_l": ["metro", "mitr"], "de": ["Fläche", "Quadratmeter", "Größe", "Hektar"], "tr": ["alan", "metrekare", "büyüklük", "dönüm", "hektar"]}},
    "disponibilite": {"family": "Lot", "kind": "attribut", "labels": {
        "fr": ["disponible", "disponibles", "libre", "disponibilité"], "en": ["available", "free", "availability", "vacant"],
        "ar": ["متاح", "متوفر", "متوفرة", "شاغرة"], "tn": ["فما", "موجود"], "tn_l": ["fama", "famma", "mawjoud", "disponible"],
        "dz_l": ["kayen", "kayn"], "ly_l": ["fih", "mawjoud"], "de": ["verfügbar", "frei", "verfügbare"], "tr": ["müsait", "boş", "mevcut", "uygun"]}},
    "moins_cher": {"family": "Lot", "kind": "critere", "labels": {
        "fr": ["moins cher", "le moins cher", "pas cher", "meilleur prix", "économique", "bon marché", "moins chers"],
        "en": ["cheapest", "cheap", "lowest price", "least expensive", "affordable", "cheaper"],
        "ar": ["الأرخص", "أرخص", "رخيص", "أقل سعر", "أقل ثمن"], "tn": ["أرخص", "رخيص"], "tn_l": ["rkhis", "ar5es", "arkhes", "a9al soum", "rkhayes"],
        "dz_l": ["rkhis", "machi ghali"], "ly_l": ["rkhis", "arkhas"], "de": ["günstigste", "billigste", "günstig", "preiswert", "billig"],
        "tr": ["en ucuz", "ucuz", "uygun fiyatlı", "ekonomik"]}},
    "comparer": {"family": "Lot", "kind": "critere", "labels": {
        "fr": ["comparer", "comparaison", "compare", "différence", "meilleure zone"], "en": ["compare", "comparison", "versus", "difference"],
        "ar": ["قارن", "مقارنة", "الفرق"], "tn_l": ["9aren", "9arenli", "far9"], "de": ["vergleichen", "Vergleich", "vergleiche"], "tr": ["karşılaştır", "karşılaştırma", "fark"]}},
    "proche": {"family": "Commodite", "kind": "relation", "labels": {
        "fr": ["près", "proche", "à côté", "pas loin", "proximité", "près d'un", "près de"], "en": ["near", "close to", "nearby", "next to", "close"],
        "ar": ["قريب", "قريبة", "بالقرب", "قرب", "بجانب"], "tn": ["قريب", "حذا", "بحذا"], "tn_l": ["9rib", "9riba", "7dhe", "b7dhe", "mouch b3id"],
        "dz": ["قريب", "حدا"], "dz_l": ["9rib", "9rayeb", "hda"], "ly": ["قريب", "جنب"], "ly_l": ["griib", "9rib", "jamb"],
        "de": ["nähe", "in der Nähe", "nahe", "neben", "nah"], "tr": ["yakın", "yakınında", "yanında", "civarında"]}},

    # ----- Commodités (distances : zone_commodites ; services : zone_services) -----
    "port": {"family": "Commodite", "com_id": 2, "labels": {
        "fr": ["port", "port maritime", "port de commerce"], "en": ["port", "seaport", "harbour", "harbor"],
        "ar": ["ميناء", "الميناء", "مرفأ", "ميناء تجاري"], "tn": ["بور", "مرسى", "الميناء"], "tn_l": ["port", "el port", "mina", "marsa"],
        "dz": ["بور", "ميناء"], "dz_l": ["port", "lpor", "mina"], "ly": ["ميناء", "المينا"], "ly_l": ["mina", "el mina"],
        "de": ["Hafen", "Seehafen", "Hafens"], "tr": ["liman", "limana", "limanı"]}},
    "aeroport": {"family": "Commodite", "com_id": 1, "labels": {
        "fr": ["aéroport", "aeroport"], "en": ["airport"], "ar": ["مطار", "المطار"], "tn": ["المطار", "ايروبور"], "tn_l": ["matar", "aeroport", "airport", "el matar"],
        "dz_l": ["matar", "aeroport"], "ly_l": ["matar"], "de": ["Flughafen"], "tr": ["havalimanı", "havaalanı"]}},
    "gare": {"family": "Commodite", "com_id": 3, "labels": {
        "fr": ["gare", "gare ferroviaire", "train", "chemin de fer", "voie ferrée"], "en": ["railway station", "train station", "railway", "rail"],
        "ar": ["محطة قطار", "محطة القطار", "السكة الحديدية", "قطار"], "tn": ["الڨار", "القار", "التران"], "tn_l": ["gar", "el gar", "train", "tran", "ma7atta"],
        "dz_l": ["lagar", "train"], "ly_l": ["ma7attat el 9itar"], "de": ["Bahnhof", "Bahn", "Eisenbahn", "Zug"], "tr": ["tren istasyonu", "istasyon", "demiryolu", "tren"]}},
    "autoroute": {"family": "Commodite", "com_id": 4, "labels": {
        "fr": ["autoroute", "autoroutes"], "en": ["highway", "motorway", "freeway"], "ar": ["الطريق السيارة", "طريق سيارة", "طريق سريع"],
        "tn": ["الأوتوروت", "الطريق السيارة"], "tn_l": ["autoroute", "otoroute", "l'autoroute"], "dz_l": ["autoroute", "tri9 sayar"],
        "ly_l": ["tri9 sari3"], "de": ["Autobahn"], "tr": ["otoyol", "otoban"]}},
    "route_nationale": {"family": "Commodite", "com_id": 5, "labels": {
        "fr": ["route nationale", "route", "GP"], "en": ["national road", "main road"], "ar": ["طريق وطنية", "الطريق الوطنية"],
        "tn_l": ["route", "tri9"], "de": ["Nationalstraße", "Straße"], "tr": ["ana yol", "devlet yolu"]}},
    "electricite": {"family": "Commodite", "com_id": 6, "labels": {
        "fr": ["électricité", "electricite", "courant", "STEG", "moyenne tension"], "en": ["electricity", "power", "power supply"],
        "ar": ["كهرباء", "الكهرباء", "الستاغ"], "tn": ["ضو", "الضو", "كهرباء"], "tn_l": ["dhaw", "dhou", "kahraba", "steg", "courant"],
        "de": ["Strom", "Elektrizität"], "tr": ["elektrik"]}},
    "eau": {"family": "Commodite", "com_id": 7, "labels": {
        "fr": ["eau", "eau potable", "SONEDE"], "en": ["water", "water supply"], "ar": ["ماء", "الماء", "المياه", "الصوناد"],
        "tn_l": ["el ma", "sonede"], "de": ["Wasser"], "tr": ["su"]}},
    "gaz": {"family": "Commodite", "com_id": 8, "labels": {
        "fr": ["gaz", "gaz naturel"], "en": ["gas", "natural gas"], "ar": ["غاز", "الغاز", "الغاز الطبيعي"], "tn_l": ["gaz", "ghaz"],
        "de": ["Gas", "Erdgas"], "tr": ["gaz", "doğalgaz", "doğal gaz"]}},
    "telephone": {"family": "Commodite", "com_id": 11, "labels": {
        "fr": ["téléphone", "fibre optique", "internet", "télécom"], "en": ["telephone", "phone line", "fiber", "internet"],
        "ar": ["هاتف", "الألياف البصرية", "انترنت"], "tn_l": ["telephone", "internet", "fibre"], "de": ["Telefon", "Glasfaser", "Internet"], "tr": ["telefon", "fiber", "internet"]}},
    "banque": {"family": "Commodite", "service": "banque", "labels": {
        "fr": ["agence bancaire"], "en": ["bank branch"], "ar": ["فرع بنكي"], "de": ["Bankfiliale"], "tr": ["banka şubesi"]}},
    "hopital": {"family": "Commodite", "service": "hopital", "labels": {
        "fr": ["hôpital", "hopital", "clinique"], "en": ["hospital", "clinic"], "ar": ["مستشفى", "مصحة"], "tn_l": ["sbitar", "clinique"],
        "de": ["Krankenhaus", "Klinik"], "tr": ["hastane", "klinik"]}},
    "hotel": {"family": "Commodite", "service": "hotel", "labels": {
        "fr": ["hôtel", "hotel"], "en": ["hotel"], "ar": ["نزل", "فندق"], "tn_l": ["otel", "hotel"], "de": ["Hotel"], "tr": ["otel"]}},
    "poste": {"family": "Commodite", "service": "poste", "labels": {
        "fr": ["poste", "bureau de poste"], "en": ["post office"], "ar": ["مكتب بريد", "البريد"], "tn_l": ["la poste", "el bousta"], "de": ["Post", "Postamt"], "tr": ["postane"]}},
    "restaurant": {"family": "Commodite", "service": "restaurant", "labels": {
        "fr": ["restaurant"], "en": ["restaurant"], "ar": ["مطعم"], "tn_l": ["restau", "restaurant"], "de": ["Restaurant"], "tr": ["restoran", "lokanta"]}},
    "ecole": {"family": "Commodite", "service": "ecole", "labels": {
        "fr": ["école", "lycée", "université", "faculté"], "en": ["school", "university"], "ar": ["مدرسة", "معهد", "كلية", "جامعة"],
        "tn_l": ["madrsa", "fac", "lycée"], "de": ["Schule", "Universität"], "tr": ["okul", "üniversite"]}},

    # ----- Secteurs d'activité (relations : organisme compétent, commodités utiles) -----
    "agroalimentaire": {"family": "SecteurActivite", "organisme": ["APII"], "necessite": ["eau", "autoroute"],
        "why": {"eau": "les industries agroalimentaires consomment beaucoup d'eau", "autoroute": "pour la distribution des produits frais"},
        "labels": {"fr": ["agroalimentaire", "agro-alimentaire", "industrie alimentaire", "transformation alimentaire", "conserverie", "laiterie", "biscuiterie", "pâtes", "boissons"],
                   "en": ["food processing", "agri-food", "food industry", "dairy", "cannery"], "ar": ["صناعات غذائية", "الصناعات الغذائية", "تحويل غذائي", "مصبرات", "ألبان"],
                   "tn": ["ماكلة", "معمل ماكلة"], "tn_l": ["makla", "sina3a ghidha2iya", "conserverie", "ma3mel makla"], "de": ["Lebensmittel", "Lebensmittelindustrie", "Nahrungsmittel", "Konserven"],
                   "tr": ["gıda", "gıda sanayi", "gıda işleme", "konserve"]}},
    "huile_olive": {"family": "SecteurActivite", "parent": "agroalimentaire", "organisme": ["APII", "APIA"], "necessite": ["eau"],
        "why": {"eau": "la trituration des olives exige de l'eau et un rejet contrôlé (ONAS)"},
        "labels": {"fr": ["huile d'olive", "huilerie", "olives", "trituration"], "en": ["olive oil", "olive mill", "olives"],
                   "ar": ["زيت الزيتون", "معصرة", "زيتون"], "tn": ["زيت زيتونة", "معصرة", "زيتون"], "tn_l": ["zit zitoun", "zitouna", "zitoun", "ma3sra", "zit"],
                   "de": ["Olivenöl", "Ölmühle", "Oliven"], "tr": ["zeytinyağı", "zeytin", "yağhane"]}},
    "peche": {"family": "SecteurActivite", "organisme": ["APIA"], "necessite": ["port"],
        "why": {"port": "le débarquement et l'export des produits de la mer se font par un port", "APIA": "l'APIA traite les projets de pêche et d'aquaculture"},
        "labels": {"fr": ["pêche", "peche", "poisson", "produits de la mer", "sardine", "sardines", "thon", "aquaculture", "conserve de poisson"],
                   "en": ["fishing", "fish", "seafood", "sardine", "sardines", "tuna", "aquaculture", "fishery"],
                   "ar": ["صيد بحري", "الصيد البحري", "سمك", "أسماك", "سردين", "تن", "تربية الأحياء المائية"],
                   "tn": ["حوت", "سردينة", "سردين", "صيد"], "tn_l": ["7out", "hout", "sardine", "sardina", "sardin", "sayd", "thon", "tonn"],
                   "dz": ["حوت", "سردين"], "dz_l": ["7out", "sardine", "sardin"], "ly": ["حوت", "سمك", "سردين"], "ly_l": ["7out", "samak", "sardin"],
                   "de": ["Fischerei", "Fisch", "Sardinen", "Meeresfrüchte", "Thunfisch", "Aquakultur"], "tr": ["balıkçılık", "balık", "sardalya", "ton balığı", "su ürünleri"]}},
    "textile": {"family": "SecteurActivite", "organisme": ["APII"], "necessite": ["port"],
        "why": {"port": "le textile tunisien est surtout exportateur"},
        "labels": {"fr": ["textile", "habillement", "confection", "couture", "vêtements", "tissage"], "en": ["textile", "textiles", "clothing", "garment", "apparel"],
                   "ar": ["نسيج", "ملابس", "خياطة", "النسيج"], "tn": ["خياطة", "حوايج"], "tn_l": ["khiata", "7wayej", "textile", "confection"],
                   "de": ["Textil", "Bekleidung", "Kleidung"], "tr": ["tekstil", "giyim", "konfeksiyon", "hazır giyim"]}},
    "cuir_chaussure": {"family": "SecteurActivite", "organisme": ["APII"], "necessite": [],
        "labels": {"fr": ["cuir", "chaussure", "chaussures", "maroquinerie"], "en": ["leather", "shoes", "footwear"], "ar": ["جلود", "أحذية", "الجلد"],
                   "tn_l": ["jeld", "sabbat", "sbabet"], "de": ["Leder", "Schuhe"], "tr": ["deri", "ayakkabı"]}},
    "mecanique": {"family": "SecteurActivite", "organisme": ["APII"], "necessite": ["autoroute", "electricite"],
        "why": {"autoroute": "transport de pièces lourdes", "electricite": "machines-outils"},
        "labels": {"fr": ["mécanique", "métallurgie", "métallique", "soudure", "chaudronnerie", "pièces automobiles"],
                   "en": ["mechanical", "metalworking", "metallurgy", "auto parts"], "ar": ["ميكانيك", "صناعات ميكانيكية", "تعدين", "معادن"],
                   "tn_l": ["mecanique", "7dida", "soudure"], "de": ["Maschinenbau", "Metall", "Metallverarbeitung", "Autoteile"], "tr": ["makine", "metal", "otomotiv parçaları"]}},
    "electrique": {"family": "SecteurActivite", "organisme": ["APII"], "necessite": ["aeroport", "electricite"],
        "why": {"aeroport": "composants légers souvent expédiés par avion"},
        "labels": {"fr": ["électrique", "électronique", "câblage", "composants électroniques"], "en": ["electrical", "electronics", "wiring", "cables"],
                   "ar": ["كهربائية", "إلكترونيك", "كوابل"], "tn_l": ["electronique", "cablage", "kablage"], "de": ["Elektronik", "Elektro", "Kabel"], "tr": ["elektronik", "kablo", "elektrik sanayi"]}},
    "chimie": {"family": "SecteurActivite", "organisme": ["APII", "ANPE"], "necessite": ["gaz", "port"],
        "why": {"gaz": "procédés chimiques", "ANPE": "étude d'impact environnemental obligatoire"},
        "labels": {"fr": ["chimie", "chimique", "détergent", "peinture", "cosmétique", "plastique", "plasturgie"],
                   "en": ["chemical", "chemicals", "plastics", "cosmetics", "paint"], "ar": ["كيمياء", "صناعات كيميائية", "بلاستيك", "دهن"],
                   "tn_l": ["kimya", "plastique", "detergent"], "de": ["Chemie", "Kunststoff", "Farben"], "tr": ["kimya", "plastik", "boya", "kozmetik"]}},
    "materiaux_construction": {"family": "SecteurActivite", "organisme": ["APII", "ANPE"], "necessite": ["gaz", "autoroute"],
        "why": {"gaz": "fours (céramique, verre)", "autoroute": "produits lourds"},
        "labels": {"fr": ["matériaux de construction", "céramique", "verre", "ciment", "carrelage", "briqueterie", "marbre"],
                   "en": ["building materials", "construction materials", "ceramics", "glass", "cement", "tiles"], "ar": ["مواد البناء", "خزف", "بلور", "اسمنت", "رخام"],
                   "tn_l": ["materiaux", "jlizz", "brik", "ciment", "marbre"], "de": ["Baustoffe", "Keramik", "Glas", "Zement"], "tr": ["yapı malzemeleri", "seramik", "cam", "çimento"]}},
    "bois_meuble": {"family": "SecteurActivite", "organisme": ["APII"], "necessite": [],
        "labels": {"fr": ["bois", "meuble", "meubles", "menuiserie", "ameublement"], "en": ["wood", "furniture", "carpentry"], "ar": ["خشب", "أثاث", "نجارة"],
                   "tn_l": ["5chab", "khchab", "meuble", "njara"], "de": ["Holz", "Möbel", "Schreinerei"], "tr": ["ahşap", "mobilya", "marangoz"]}},
    "pharmaceutique": {"family": "SecteurActivite", "organisme": ["APII"], "necessite": ["eau"],
        "labels": {"fr": ["pharmaceutique", "médicament", "parapharmaceutique"], "en": ["pharmaceutical", "pharma", "medicine"], "ar": ["صناعة الأدوية", "أدوية"],
                   "tn_l": ["dwa", "pharmacie"], "de": ["Pharma", "Medikamente"], "tr": ["ilaç", "eczacılık"]}},
    "logistique": {"family": "SecteurActivite", "organisme": ["APII"], "necessite": ["autoroute", "port"],
        "why": {"autoroute": "flux de camions", "port": "conteneurs import-export"},
        "labels": {"fr": ["logistique", "entrepôt", "stockage", "transport"], "en": ["logistics", "warehouse", "storage", "distribution"],
                   "ar": ["لوجستيك", "مخزن", "تخزين"], "tn": ["دبو", "مخزن"], "tn_l": ["ma5zen", "makhzen", "dbou"], "de": ["Logistik", "Lager", "Lagerhaus"], "tr": ["lojistik", "depo", "depolama"]}},
    "recyclage": {"family": "SecteurActivite", "organisme": ["APII", "ANPE"], "necessite": ["autoroute"],
        "labels": {"fr": ["recyclage", "valorisation des déchets", "déchets"], "en": ["recycling", "waste"], "ar": ["رسكلة", "تثمين النفايات"],
                   "tn_l": ["recyclage", "raskla"], "de": ["Recycling"], "tr": ["geri dönüşüm", "atık"]}},
    "artisanat": {"family": "SecteurActivite", "organisme": ["APII"], "necessite": [],
        "labels": {"fr": ["artisanat", "artisan", "petits métiers", "atelier"], "en": ["crafts", "handicraft", "artisan", "workshop"], "ar": ["صناعات تقليدية", "حرف", "حرفي", "ورشة"],
                   "tn": ["صنعة", "حرفة"], "tn_l": ["san3a", "7orfa", "atelier", "artisan"], "de": ["Handwerk", "Werkstatt"], "tr": ["el sanatları", "zanaat", "atölye"]}},
    "agriculture": {"family": "SecteurActivite", "organisme": ["APIA"], "necessite": ["eau"],
        "labels": {"fr": ["agricole", "agriculture", "élevage", "dattes"], "en": ["agriculture", "farming", "livestock", "dates"], "ar": ["فلاحة", "فلاحي", "تربية الماشية", "تمور"],
                   "tn": ["فلاحة", "دقلة"], "tn_l": ["fle7a", "fla7a", "deglet", "dgla"], "de": ["Landwirtschaft", "Datteln"], "tr": ["tarım", "hurma", "hayvancılık"]}},

    # ----- Démarches -----
    "pieces": {"family": "Demarche", "labels": {
        "fr": ["documents", "pièces", "pièces à fournir", "dossier", "papiers", "documents requis", "justificatifs"],
        "en": ["documents", "papers", "required documents", "paperwork", "file"], "ar": ["الوثائق", "وثائق", "الوثائق المطلوبة", "ملف", "أوراق"],
        "tn": ["ورق", "الأوراق", "الدوسي"], "tn_l": ["wra9", "lwra9", "dossier", "papiers", "documents"], "dz_l": ["lwra9", "papiers"], "ly_l": ["wra9", "awra9"],
        "de": ["Unterlagen", "Dokumente", "Papiere", "erforderliche Unterlagen"], "tr": ["belgeler", "evrak", "gerekli belgeler", "dosya"]}},
    "procedure": {"family": "Demarche", "labels": {
        "fr": ["procédure", "démarche", "démarches", "étapes", "comment faire", "délai", "délais", "combien de temps"], "en": ["procedure", "process", "steps", "how to", "timeline", "how long"],
        "ar": ["إجراءات", "الإجراءات", "مراحل", "خطوات", "آجال"], "tn": ["الإجراءات", "كيفاش نعمل"], "tn_l": ["kifech na3mel", "ijra2at", "etapes", "procedure"],
        "de": ["Verfahren", "Ablauf", "Schritte", "Fristen"], "tr": ["prosedür", "işlem", "adımlar", "süreç", "nasıl yapılır"]}},
    "declaration_apii": {"family": "Demarche", "organisme": ["APII"], "labels": {
        "fr": ["déclaration", "déclarer mon projet", "attestation de dépôt", "ADD"], "en": ["project declaration", "declare my project"], "ar": ["تصريح بالاستثمار", "التصريح بالمشروع"],
        "de": ["Projektanmeldung"], "tr": ["proje beyanı"]}},
    "etude_projet": {"family": "Demarche", "labels": {
        "fr": ["étude de projet", "étude", "business plan", "étude de faisabilité"], "en": ["project study", "feasibility study", "business plan"],
        "ar": ["دراسة مشروع", "دراسة جدوى"], "tn_l": ["dirasa", "etude"], "de": ["Projektstudie", "Machbarkeitsstudie"], "tr": ["proje etüdü", "fizibilite"]}},

    # ----- Incitations -----
    "subvention": {"family": "Incitation", "organisme": ["APII", "TIA"], "labels": {
        "fr": ["subvention", "subventions", "prime", "primes", "aide de l'état", "avantages", "incitations", "incitation", "développement régional"],
        "en": ["subsidy", "subsidies", "grant", "incentive", "incentives", "benefits", "regional development"],
        "ar": ["منحة", "منح", "حوافز", "امتيازات", "التنمية الجهوية", "دعم الدولة"], "tn": ["منحة", "إمتيازات"], "tn_l": ["min7a", "imtiyazat", "avantages", "subvention", "prime"],
        "dz_l": ["da3m", "avantages"], "ly_l": ["da3m", "min7a"], "de": ["Subvention", "Förderung", "Zuschuss", "Anreize", "Prämie"], "tr": ["teşvik", "hibe", "destek", "sübvansiyon", "teşvikler"]}},
    "exoneration": {"family": "Incitation", "organisme": ["APII", "TIA"], "labels": {
        "fr": ["exonération", "exonérations", "avantages fiscaux", "impôt", "fiscal", "TFP"], "en": ["tax exemption", "tax", "tax incentives"],
        "ar": ["إعفاء جبائي", "امتيازات جبائية", "ضرائب"], "tn_l": ["dhriba", "ida", "exoneration"], "de": ["Steuerbefreiung", "Steuer"], "tr": ["vergi muafiyeti", "vergi"]}},

    # ----- Projet -----
    "projet": {"family": "Projet", "labels": {
        "fr": ["projet", "usine", "unité", "entreprise", "société", "investir", "créer", "implanter"], "en": ["project", "factory", "plant", "company", "invest", "set up"],
        "ar": ["مشروع", "مصنع", "شركة", "استثمار", "وحدة"], "tn": ["مشروع", "معمل", "كمبانية"], "tn_l": ["projet", "mechrou3", "machrou3", "ma3mel", "usine", "cherka"],
        "dz": ["مشروع", "لوزين"], "dz_l": ["projet", "lusine", "mechrou3"], "ly": ["مشروع", "مصنع"], "ly_l": ["mashrou3", "masna3"],
        "de": ["Projekt", "Fabrik", "Werk", "Unternehmen", "investieren"], "tr": ["proje", "fabrika", "tesis", "şirket", "yatırım yapmak"]}},
    "emplois": {"family": "Projet", "labels": {
        "fr": ["emplois", "emploi", "postes", "employés", "salariés", "ouvriers"], "en": ["jobs", "employees", "workers", "staff"], "ar": ["مواطن شغل", "عمال", "موظفين"],
        "tn": ["خدامة"], "tn_l": ["5adema", "khaddema", "3omel"], "de": ["Arbeitsplätze", "Mitarbeiter"], "tr": ["istihdam", "çalışan", "işçi"]}},
    "investissement": {"family": "Projet", "labels": {
        "fr": ["investissement", "budget", "capital", "montant", "financement"], "en": ["investment", "budget", "capital", "funding"], "ar": ["استثمار", "ميزانية", "رأس مال", "تمويل"],
        "tn_l": ["budget", "flous", "capital"], "de": ["Investition", "Budget", "Kapital"], "tr": ["yatırım", "bütçe", "sermaye"]}},
    "export": {"family": "Projet", "labels": {
        "fr": ["export", "exporter", "exportation", "totalement exportateur"], "en": ["export", "exporting"], "ar": ["تصدير", "مصدر كليا"], "tn_l": ["export", "tasdir"],
        "de": ["Export", "exportieren"], "tr": ["ihracat", "ihraç"]}},

    # ----- Services de l'AFI (section IV.6) -----
    "svc_acquisition": {"family": "ServiceAFI", "kb": [12, 13, 14, 15, 16, 17], "labels": {
        "fr": ["acquisition d'un lot", "acheter un lot", "acheter un terrain", "achat", "demande d'acquisition", "réserver un lot", "acquérir"],
        "en": ["buy a plot", "buy land", "purchase", "acquisition", "acquire a plot"], "ar": ["اقتناء", "اقتناء قطعة أرض", "شراء", "مطلب اقتناء"],
        "tn": ["نشري", "نشري قطعة"], "tn_l": ["nechri", "nochri", "chri", "nechri terrain"], "dz_l": ["nechri", "nachri"], "ly_l": ["nishri", "nabi nishri"],
        "de": ["kaufen", "erwerben", "Kauf", "Erwerb"], "tr": ["satın almak", "satın al", "almak istiyorum", "satın alma"]}},
    "svc_enchere": {"family": "ServiceAFI", "kb": [24, 25], "labels": {
        "fr": ["vente aux enchères", "enchère", "enchères", "adjudication", "vente publique"], "en": ["auction", "public sale", "bid"],
        "ar": ["بتة", "بتة عمومية", "مزاد", "البيع بالمزاد العلني"], "tn": ["بتة"], "tn_l": ["betta", "beta", "l'enchère"], "de": ["Versteigerung", "Auktion"], "tr": ["ihale", "açık artırma", "müzayede"]}},
    "svc_situation_fonciere": {"family": "ServiceAFI", "kb": [18], "labels": {
        "fr": ["attestation de situation foncière", "situation foncière", "certificat de situation foncière", "situation du lot", "état du lot"],
        "en": ["land status certificate", "land situation certificate", "status of the plot"], "ar": ["شهادة في الوضعية العقارية", "الوضعية العقارية"],
        "tn_l": ["wath3iya 3a9ariya", "situation fonciere"], "de": ["Grundstücksbescheinigung", "Grundbuchauszug"], "tr": ["tapu durum belgesi", "arsa durum belgesi"]}},
    "svc_hypotheque": {"family": "ServiceAFI", "kb": [19], "labels": {
        "fr": ["attestation d'insertion d'hypothèque", "hypothèque", "insertion d'hypothèque"], "en": ["mortgage", "mortgage certificate", "mortgage registration"],
        "ar": ["شهادة ترسيم رهن", "رهن", "ترسيم الرهن"], "tn_l": ["rahn", "hypotheque"], "de": ["Hypothek", "Hypothekenbescheinigung"], "tr": ["ipotek", "ipotek belgesi"]}},
    "svc_mainlevee": {"family": "ServiceAFI", "kb": [23], "labels": {
        "fr": ["attestation de mainlevée", "mainlevée", "main levée", "levée d'hypothèque"], "en": ["release", "mortgage release", "lien release"],
        "ar": ["رفع اليد", "شهادة رفع اليد", "رفع الرهن"], "tn_l": ["raf3 el yed", "mainlevee"], "de": ["Löschungsbewilligung", "Hypothekenlöschung"], "tr": ["ipotek fekki", "ipotek kaldırma"]}},
    "svc_acte_precision": {"family": "ServiceAFI", "kb": [20], "labels": {
        "fr": ["acte de précision", "contrat final", "acte définitif", "titre foncier", "propriété distincte"], "en": ["final contract", "final deed", "title deed", "land title"],
        "ar": ["عقد تحديد", "العقد النهائي", "رسم عقاري", "شهادة ملكية"], "tn_l": ["titre foncier", "contrat final", "rasm 3a9ari"], "de": ["endgültiger Vertrag", "Grundbuch", "Eigentumsurkunde"], "tr": ["kesin sözleşme", "tapu"]}},
    "svc_autorisation_vente": {"family": "ServiceAFI", "kb": [21], "labels": {
        "fr": ["autorisation de vente", "leasing", "crédit-bail", "société de leasing"], "en": ["sale authorization", "leasing", "lease financing"],
        "ar": ["ترخيص في البيع", "إيجار مالي", "ليزينغ"], "tn_l": ["leasing", "lizing"], "de": ["Verkaufsgenehmigung", "Leasing"], "tr": ["satış izni", "leasing", "finansal kiralama"]}},
    "svc_copie_conforme": {"family": "ServiceAFI", "kb": [22], "labels": {
        "fr": ["copie conforme", "copie du contrat", "duplicata", "copie de l'acte"], "en": ["certified copy", "copy of the contract", "duplicate"],
        "ar": ["نسخة مطابقة للأصل", "نسخة من العقد"], "tn_l": ["copie", "nos5a", "noskha"], "de": ["beglaubigte Kopie", "Vertragskopie", "Abschrift"], "tr": ["onaylı suret", "sözleşme sureti", "kopya"]}},

    # ----- Besoins exprimés sans nom de service (BF22) -> services candidats -----
    "besoin_pret": {"family": "Demarche", "kind": "besoin", "services": ["svc_hypotheque", "svc_mainlevee"], "labels": {
        "fr": ["banque", "prêt", "pret", "crédit", "credit", "emprunt", "prêt bancaire", "financement bancaire"], "en": ["bank", "loan", "credit", "bank loan", "borrow"],
        "ar": ["بنك", "البنك", "قرض", "قرض بنكي", "سلفة"], "tn": ["بنك", "البنك", "كريدي", "سلفة"], "tn_l": ["bank", "el bank", "banka", "kredi", "kridi", "credit", "selfa"],
        "dz": ["بنكة", "كريدي"], "dz_l": ["banka", "kridi", "credit"], "ly": ["مصرف", "سلفة", "قرض"], "ly_l": ["masraf", "selfa", "9ard"],
        "de": ["Bank", "Kredit", "Darlehen", "Bankkredit"], "tr": ["banka", "kredi", "borç", "banka kredisi"]}},
    "besoin_document": {"family": "Demarche", "kind": "besoin", "services": ["svc_situation_fonciere", "svc_hypotheque", "svc_mainlevee", "svc_copie_conforme", "svc_acte_precision"], "labels": {
        "fr": ["papier", "attestation", "certificat", "document officiel", "un papier"], "en": ["paper", "certificate", "official document", "a document"],
        "ar": ["ورقة", "شهادة", "وثيقة"], "tn": ["ورقة", "شهادة"], "tn_l": ["wra9a", "chhada", "attestation", "papier"], "dz_l": ["lwar9a", "papier"], "ly_l": ["war9a", "shahada"],
        "de": ["Papier", "Bescheinigung", "Dokument", "Nachweis"], "tr": ["belge", "kağıt", "sertifika", "evrak"]}},
    "besoin_vendre": {"family": "Demarche", "kind": "besoin", "services": ["svc_autorisation_vente"], "labels": {
        "fr": ["vendre mon lot", "vendre", "céder mon lot", "revendre"], "en": ["sell my plot", "sell"], "ar": ["بيع", "أبيع"], "tn_l": ["nbi3", "nbi3 terrain"],
        "de": ["verkaufen"], "tr": ["satmak", "satış"]}},
    "besoin_contrat": {"family": "Demarche", "kind": "besoin", "services": ["svc_copie_conforme", "svc_acte_precision"], "labels": {
        "fr": ["contrat", "mon contrat", "contrat de vente", "acte"], "en": ["contract", "my contract", "deed"], "ar": ["عقد", "العقد", "عقد البيع"], "tn_l": ["contrat", "3a9d"],
        "de": ["Vertrag", "Kaufvertrag"], "tr": ["sözleşme", "satış sözleşmesi"]}},

    # ----- Intentions conversationnelles -----
    "contact": {"family": "Organisme", "kind": "intention", "labels": {
        "fr": ["contact", "contacter", "téléphone de l'afi", "adresse", "joindre"], "en": ["contact", "phone number", "address", "reach"],
        "ar": ["اتصال", "رقم الهاتف", "العنوان"], "tn_l": ["noumrou", "numero", "contact", "win nal9akom"], "de": ["Kontakt", "Telefonnummer", "Adresse"], "tr": ["iletişim", "telefon numarası", "adres"]}},
    "salutation": {"family": "Projet", "kind": "intention", "labels": {
        "fr": ["bonjour", "bonsoir", "salut"], "en": ["hello", "hi", "good morning"], "ar": ["مرحبا", "السلام عليكم", "صباح الخير"], "tn": ["عسلامة", "أهلا"],
        "tn_l": ["aslema", "3aslema", "ahla", "salam"], "dz_l": ["salam", "saha"], "ly_l": ["salam", "marhba"], "de": ["hallo", "guten tag"], "tr": ["merhaba", "selam", "iyi günler"]}},
}


# ----- Enrichissement derja : vocabulaire réellement employé par les investisseurs tunisiens (oral, arabizi).
# Ajouté sans toucher aux entrées ci-dessus ; l'apprentissage automatique complète ensuite le graphe.
CONCEPTS["energie"] = {"family": "SecteurActivite", "organisme": ["APII"], "necessite": ["electricite", "autoroute"],
    "why": {"electricite": "raccordement au réseau électrique pour injecter ou consommer l'énergie produite",
            "autoroute": "acheminement des panneaux et équipements"},
    "labels": {"fr": ["énergie", "énergie solaire", "panneaux solaires", "photovoltaïque", "énergie renouvelable", "énergies renouvelables", "éolien", "centrale solaire"],
               "en": ["solar", "solar panels", "photovoltaic", "renewable energy", "solar farm", "wind energy"],
               "ar": ["طاقة شمسية", "الطاقة الشمسية", "ألواح شمسية", "طاقة متجددة", "الطاقات المتجددة", "طاقة الرياح"],
               "tn": ["طاقة شمسية", "بانو سولار", "ألواح شمسية"], "tn_l": ["panneaux solaires", "panneau solaire", "solaire", "photovoltaique", "ta9a chamsiya", "taka chamsia", "panno", "energie"],
               "de": ["Solar", "Solaranlage", "Photovoltaik", "erneuerbare Energie"], "tr": ["güneş enerjisi", "güneş paneli", "yenilenebilir enerji"]}}

_DERJA = {
    "agroalimentaire": {
        "fr": ["boulangerie", "boulangerie industrielle", "pâtisserie", "minoterie", "semoulerie", "chocolaterie", "confiserie", "fromagerie", "dattes", "harissa", "jus"],
        "tn": ["خبز", "مخبزة", "كوشة", "حليب", "جبن", "مقرونة", "كسكسي", "مطحنة", "عصير", "هريسة", "تمر", "حلويات", "ماكلة"],
        "tn_l": ["5obz", "khobz", "khubz", "khebz", "boulangerie", "koucha", "mkhbza", "ma5bza", "patisserie", "7lib", "halib", "jben", "fromage",
                 "ma9rouna", "makrouna", "couscous", "kosksi", "farina", "mat7na", "mte7na", "biscuit", "jus", "3assir", "chocolat", "glace",
                 "harissa", "tmar", "dattes", "7alwa", "7elwa", "gateaux"],
        "ar": ["مخبزة", "مطحنة", "حلويات", "تمور", "عصائر", "ألبان ومشتقاتها"]},
    "textile": {"tn": ["حوايج", "دبش", "تريكو"], "tn_l": ["7wayej", "hwayej", "dbech", "jeans", "tricot", "broderie", "khayat", "khiyata", "khyata"]},
    "mecanique": {"tn": ["حديد", "حدادة"], "tn_l": ["7did", "hdid", "7dada", "tolerie", "pieces auto", "garage", "usinage"]},
    "materiaux_construction": {"tn": ["ياجور", "بلاط", "جبس", "سيمان"], "tn_l": ["yajour", "ajour", "blat", "carrelage", "jbes", "gypse", "simen", "beton"]},
    "chimie": {"tn": ["صابون", "دهن", "بلاستيك", "مواد تنظيف"], "tn_l": ["plastic", "sabon", "saboun", "savon", "dhan", "peinture", "javel", "produits menage"]},
    "logistique": {"fr": ["dépôt", "plateforme logistique"], "tn": ["دبو", "تخزين", "ستوك"],
                   "tn_l": ["depot", "dépôt", "entrepot", "stock", "stockage", "tkhazin", "camion", "camionet", "transport"]},
    "bois_meuble": {"tn": ["نجارة", "موبيليا", "خشب"], "tn_l": ["menuiserie", "najjar", "mobilier", "khachab"]},
    "pharmaceutique": {"tn": ["دواء", "دوا", "صيدلية"], "tn_l": ["dwe", "dawa", "medicament"]},
    "recyclage": {"tn": ["زبلة", "رسكلة", "فضلات"], "tn_l": ["zbal", "zebla", "recycler", "fadhlet"]},
    "projet": {"tn": ["مصنع", "مصنعة", "معمل"], "tn_l": ["mosna3", "msna3", "masna3", "ma3mel", "m3amel", "mo3mel", "usine", "unite", "unité"]},
}
for _key, _labels in _DERJA.items():
    _c = CONCEPTS.get(_key)
    if not _c:
        continue
    for _lang, _words in _labels.items():
        _cur = _c["labels"].setdefault(_lang, [])
        _cur.extend(w for w in _words if w not in _cur)
