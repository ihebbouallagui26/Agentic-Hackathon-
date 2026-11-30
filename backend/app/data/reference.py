"""Référentiels stables déduits de la base de l'AFI.

- GOUVERNORATS : gouv_id de la table `zones` -> noms. Correspondance vérifiée sur les
  réponses réelles de Dalila (chatbot_logs) : 1=Tunis … 24=Zaghouan.
- COMMODITES : com_id de `zone_commodites` -> clé de concept de l'ontologie.
- Règle « lot disponible » : LOT_ETAT=1 ET LOT_ETAPE=1 dans une zone visible (zone_show=1).
  Vérifiée : les 56 lots proposés par Dalila dans le journal respectent tous cette règle.
"""

GOUVERNORATS = {
    1: {"fr": "Tunis", "ar": "تونس", "en": "Tunis", "de": "Tunis", "tr": "Tunus", "latn": ["tunis", "tounes", "tounis", "tunus"], "region": "grand_tunis"},
    2: {"fr": "Ariana", "ar": "أريانة", "en": "Ariana", "de": "Ariana", "tr": "Ariana", "latn": ["ariana", "aryana"], "region": "grand_tunis"},
    3: {"fr": "Ben Arous", "ar": "بن عروس", "en": "Ben Arous", "de": "Ben Arous", "tr": "Ben Arous", "latn": ["ben arous", "benarous", "ben 3arous"], "region": "grand_tunis"},
    4: {"fr": "La Manouba", "ar": "منوبة", "en": "Manouba", "de": "Manouba", "tr": "Manouba", "latn": ["manouba", "la manouba", "mannouba"], "region": "grand_tunis"},
    5: {"fr": "Béja", "ar": "باجة", "en": "Beja", "de": "Béja", "tr": "Bace", "latn": ["beja", "béja", "bja", "beja"], "region": "interieur"},
    6: {"fr": "Bizerte", "ar": "بنزرت", "en": "Bizerte", "de": "Bizerta", "tr": "Bizerte", "latn": ["bizerte", "binzart", "bnzart", "benzart", "bizerta"], "region": "littoral"},
    7: {"fr": "Gabès", "ar": "قابس", "en": "Gabes", "de": "Gabès", "tr": "Gabes", "latn": ["gabes", "gabès", "9abes", "qabis"], "region": "littoral"},
    8: {"fr": "Gafsa", "ar": "قفصة", "en": "Gafsa", "de": "Gafsa", "tr": "Gafsa", "latn": ["gafsa", "9afsa", "qafsa"], "region": "interieur"},
    9: {"fr": "Jendouba", "ar": "جندوبة", "en": "Jendouba", "de": "Jendouba", "tr": "Jendouba", "latn": ["jendouba", "jandouba", "jendoba"], "region": "interieur"},
    10: {"fr": "Kairouan", "ar": "القيروان", "en": "Kairouan", "de": "Kairouan", "tr": "Kayrevan", "latn": ["kairouan", "9irouan", "kairawan", "qairawan", "kayrevan"], "region": "interieur"},
    11: {"fr": "Kasserine", "ar": "القصرين", "en": "Kasserine", "de": "Kasserine", "tr": "Kasserine", "latn": ["kasserine", "9asrine", "kasrine", "gasrine"], "region": "interieur"},
    12: {"fr": "Kébili", "ar": "قبلي", "en": "Kebili", "de": "Kebili", "tr": "Kebili", "latn": ["kebili", "kébili", "9bili", "gbili"], "region": "interieur"},
    13: {"fr": "Le Kef", "ar": "الكاف", "en": "El Kef", "de": "El Kef", "tr": "Kef", "latn": ["kef", "le kef", "el kef", "lkef"], "region": "interieur"},
    14: {"fr": "Mahdia", "ar": "المهدية", "en": "Mahdia", "de": "Mahdia", "tr": "Mehdiye", "latn": ["mahdia", "mehdia", "mehdiye"], "region": "littoral"},
    15: {"fr": "Médenine", "ar": "مدنين", "en": "Medenine", "de": "Medenine", "tr": "Medenine", "latn": ["medenine", "médenine", "mednine", "mednin"], "region": "littoral"},
    16: {"fr": "Monastir", "ar": "المنستير", "en": "Monastir", "de": "Monastir", "tr": "Monastir", "latn": ["monastir", "mestir", "mistir"], "region": "littoral"},
    17: {"fr": "Nabeul", "ar": "نابل", "en": "Nabeul", "de": "Nabeul", "tr": "Nabeul", "latn": ["nabeul", "nabel", "nabil"], "region": "littoral"},
    18: {"fr": "Sidi Bouzid", "ar": "سيدي بوزيد", "en": "Sidi Bouzid", "de": "Sidi Bouzid", "tr": "Sidi Bouzid", "latn": ["sidi bouzid", "sidibouzid", "sidi bouzaid"], "region": "interieur"},
    19: {"fr": "Siliana", "ar": "سليانة", "en": "Siliana", "de": "Siliana", "tr": "Siliana", "latn": ["siliana", "silyana"], "region": "interieur"},
    20: {"fr": "Sfax", "ar": "صفاقس", "en": "Sfax", "de": "Sfax", "tr": "Sfaks", "latn": ["sfax", "sfaks", "sfa9es", "safaqis"], "region": "littoral"},
    21: {"fr": "Sousse", "ar": "سوسة", "en": "Sousse", "de": "Sousse", "tr": "Sus", "latn": ["sousse", "sousa", "soussa", "susa"], "region": "littoral"},
    22: {"fr": "Tataouine", "ar": "تطاوين", "en": "Tataouine", "de": "Tataouine", "tr": "Tataouine", "latn": ["tataouine", "tataouin", "ttaouin"], "region": "interieur"},
    23: {"fr": "Tozeur", "ar": "توزر", "en": "Tozeur", "de": "Tozeur", "tr": "Tozeur", "latn": ["tozeur", "touzer", "tozer"], "region": "interieur"},
    24: {"fr": "Zaghouan", "ar": "زغوان", "en": "Zaghouan", "de": "Zaghouan", "tr": "Zaghouan", "latn": ["zaghouan", "zaghwan", "zeghouan"], "region": "interieur"},
}

# com_id -> (clé de concept, type de mesure)
COMMODITES = {
    1: ("aeroport", "distance"),
    2: ("port", "distance"),
    3: ("gare", "distance"),
    4: ("autoroute", "distance"),
    5: ("route_nationale", "distance"),
    6: ("electricite", "capacite"),
    7: ("eau", "capacite"),
    8: ("gaz", "capacite"),
    10: ("gmg", "etat"),
    11: ("telephone", "capacite"),
    12: ("assainissement_foncier", "etat"),
}
DISTANCE_KEYS = {"aeroport", "port", "gare", "autoroute", "route_nationale"}
# Catégories OSM de zone_services -> concept
SERVICES_PROCHES = {
    "bank": "banque", "clinique": "clinique", "hospital": "hopital", "hotel": "hotel",
    "poste": "poste", "restaurant": "restaurant", "ecole": "ecole", "college": "college",
    "lycee": "lycee", "faculte": "faculte", "parking": "parking",
}

LOT_DISPONIBLE_SQL = "l.LOT_ETAT = 1 AND l.LOT_ETAPE = 1"
