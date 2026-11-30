# Dalila — Agent IA de l'AFI (hackathon Agentic, cas d'usage 1)

Dalila devient un **agent** qui comprend et parle le **tunisien** (lettres arabes et arabizi), l'algérien, le libyen,
l'arabe standard, le français, l'anglais, l'allemand et le turc, à l'écrit comme à la voix. Elle enchaîne des actions
réelles (chercher, comparer, orienter, préremplir une demande), raisonne sur une **ontologie OWL/RDF**, apprend seule
de ses échecs sous **contrôle automatique**, et **n'invente aucun chiffre** : tout prix, superficie ou disponibilité
vient de la base de l'AFI.

## Démarrage (5 minutes)

```powershell
cd dalila-agent
python -m venv .venv
.venv\Scripts\python -m pip install -r backend\requirements.txt
.venv\Scripts\python backend\scripts\import_sql.py "..\Dalila use case 1\afi.sql" data\afi.db   # copie anonymisée
copy .env.example .env        # puis renseigner GEMINI_API_KEY, AZURE_SPEECH_KEY, AZURE_SPEECH_REGION, DALILA_ADMIN_TOKEN
.venv\Scripts\python -m uvicorn app.main:app --app-dir backend --port 8000
```

- Carte + Dalila : http://localhost:8000 — Supervision AFI : http://localhost:8000/admin (jeton `DALILA_ADMIN_TOKEN`)
- Sans aucune clé, Dalila fonctionne quand même (mode sans IA) : compréhension, recherche, gabarits dans les 8 langues,
  voix du navigateur. Les clés ajoutent la traduction des fiches (Gemini) et les voix tunisienne/algérienne/libyenne (Azure).
- Le micro du navigateur exige HTTPS hors `localhost` : `uvicorn app.main:app --app-dir backend --ssl-keyfile key.pem --ssl-certfile cert.pem`.
- Linux (serveur AFI, Ubuntu 24.04, Python 3.12) : mêmes commandes avec `.venv/bin/python`.

Tests et mesures :

```powershell
.venv\Scripts\python -m pytest -q                            # 44 tests (backend/tests)
cd backend; ..\.venv\Scripts\python -m app.learning.evaluate "libellé"   # tableau de mesures -> docs/MESURES.md
.venv\Scripts\python backend\scripts\demo_learning.py                # démonstration de l'apprentissage (serveur lancé)
.venv\Scripts\python backend\scripts\wer.py dossier_wav tn           # taux d'erreur de la reconnaissance vocale
```

## Structure du projet

```
dalila-agent/
├── backend/                 Serveur Python (API FastAPI + agent IA)
│   ├── app/
│   │   ├── main.py          Point d'entrée : routes HTTP (chat, voix, carte, administration)
│   │   ├── config.py        Configuration (config.yaml) et secrets (.env) ; chemins du projet
│   │   ├── agent/           Cerveau de Dalila : compréhension, décision, outils, conseiller
│   │   ├── lang/            Langues : détection, arabizi, textes des réponses en 8 langues
│   │   ├── semantic/        Ontologie OWL/RDF, liaison aux concepts, recherche par le sens
│   │   ├── engines/         Moteurs externes : IA (Gemini/Ollama), voix (Azure, Gemini TTS)
│   │   ├── data/            Accès aux données : base AFI (lecture seule), base de l'agent, vitrines
│   │   ├── learning/        Apprentissage contrôlé + évaluation (50 questions)
│   │   ├── sources/         Lecture des sites officiels (TIA, APII, APIA…)
│   │   └── core/            Sécurité : anonymisation, anti-injection, verrouillage des chiffres
│   ├── tests/               Tests automatiques (pytest)
│   ├── scripts/             Outils : import SQL, mesure de la voix, démonstration
│   ├── eval/                Jeu d'évaluation (testset.json)
│   └── requirements.txt
├── frontend/                Ce que charge le navigateur (servi sous /static)
│   ├── index.html, app.js, style.css    Carte 3D + chat Dalila
│   ├── lot3d.js             Maquette 3D des lots (Three.js)
│   ├── admin.html           Espace AFI (tableau de bord)
│   ├── voices.html          Comparateur de voix
│   ├── img/, models/, demo/, voice_samples/
│   └── uploads/             Photos ajoutées depuis l'Espace AFI (non versionnées)
├── data/                    afi.db (copie anonymisée), agent.db (journal), graphe RDF
├── docs/                    Mesures, limites, API et licences
├── config.yaml              Réglages (moteurs, langues, sources, apprentissage)
├── .env                     Clés secrètes (jamais dans le dépôt)
└── pytest.ini
```

## Mettre à jour les données de la carte (Espace AFI → « Données de la carte »)

`data/afi.db` est une copie anonymisée de la base de l'AFI, ouverte en lecture seule. Pour la mettre à jour,
l'AFI dépose un nouvel export SQL (phpMyAdmin → Exporter → SQL) dans l'Espace AFI (`backend/app/data/importer.py`) :

1. le fichier est lu, jamais exécuté ; les colonnes personnelles (promoteur, contrat, investisseur) sont vidées ;
2. la nouvelle base est contrôlée (tables et colonnes attendues, zones et lots non vides, intégrité) ; sinon refus et rien ne change ;
3. elle devient une nouvelle version `data/afi_AAAAMMJJ-HHMMSS.db` ; `data/afi_active.txt` désigne la version en service ;
4. la carte, Dalila, le graphe et la recherche basculent sans redémarrage ; un clic remet une version précédente en service.

En ligne de commande, la même conversion : `.venv\Scripts\python backend\scripts\import_sql.py chemin\afi.sql data\afi.db`.
En production, l'étape suivante est une connexion directe en lecture seule à la base MariaDB de la carte Laravel.

## Marchés publics : Nejah (cas d'usage 2), séparé de Dalila (cas d'usage 1)

Le cahier des charges de Dalila couvre les **investisseurs** (lots, zones, services de l'AFI, voix, ontologie,
apprentissage) ; les marchés publics relèvent du **cas d'usage 2**, un agent **interne** réservé aux agents de
l'AFI. Ils sont donc traités par **Nejah** (paquet `backend/nejah`, API `/api/nejah`, protégée par le code
d'accès de l'Espace AFI), et non plus par Dalila sur la carte publique :

| Assistant de Nejah | Ce qu'il fait |
|---|---|
| Passation | procédure selon l'art. 50 et commission compétente, délais, contrôle des pièces d'un dossier d'offre, tableau de comparaison des offres (jamais de proposition d'attribution : règle XI.1), contrôle d'un document de marché envoyé avec 📎 (cautions, pénalités, validité, mentions de l'art. 30, marque imposée) |
| Suivi de l'exécution | ordres de service, suspensions, avancement, décomptes, pénalités indicatives, réceptions, règlement définitif (art. 104) |
| Direction Générale | tableau de bord, marchés critiques ; registre des marchés saisi dans l'Espace AFI (source unique) |

Le contrôle des documents et des offres est fait **par règles, sans moteur d'IA** (offres et documents sont
confidentiels, section XI du cahier des charges) ; le fichier n'est pas conservé. Une question de marché posée
à Dalila reçoit une orientation vers Nejah et le contact de l'AFI (BF6, BF24).

**Données des marchés : uniquement les vraies données de l'AFI.** La base de Nejah contient les 35 marchés du
tableau de suivi fourni par l'AFI (`data/nejah/import/suivi_marches_AFI.xlsx`), importés au démarrage si la base
est vide. Aucune donnée fictive n'est importée. Mise à jour du tableau :
`.venv\Scripts\python -m nejah.scripts.importer_suivi "chemin\vers\suivi.xlsx"` (depuis `backend`).

## Intégration avec la carte Laravel

Le service expose le même contrat que Dalila : `POST /carte/chatbot`.

| Sens | Champ | Contenu |
|---|---|---|
| Entrée | `message` | Texte du visiteur (500 caractères au plus) |
| Entrée | `history` | 20 messages au plus |
| Entrée | `lang` | `tn fr en ar dz ly de tr` (indicatif : la langue est détectée) |
| Entrée | `contexte` | `{page, zone_id, lot_id, favoris}` |
| Entrée | `session_id`, `voice` | Conversation ; `voice=true` renvoie aussi `speech_text` |
| Sortie | `message` | Réponse avec `[[ZONE:id:nom]]`, `[[LOT:id:nom]]`, `[[CHOIX:texte]]`, `[[PDF:url:libellé]]` |
| Sortie | `log_id`, `source`, `action` | Journal, origine de la réponse, ouverture d'une zone |
| Sortie | `lang`, `script`, `rtl`, `steps`, `form` | Langue/écriture détectées, étapes de l'agent, formulaire prérempli |

Autres routes : `POST /carte/chatbot/avis` (F06), `POST /carte/chatbot/formulaire/confirmer` (BF11),
`POST /api/voix/stt`, `POST /api/voix/tts`, `GET /api/zones`, `GET /api/health`, et `/api/admin/*` (jeton).
Côté Laravel, `ChatbotController` peut simplement relayer la requête vers ce service (Guzzle est déjà installé) ;
`ChatbotController::reponseDeSecours` reste le filet si le service est arrêté.

## Projet du client, comptes et mémoire

- **Projet d'abord** (`backend/app/agent/projet.py`, nœud `projet_d_abord`) : avant de proposer des lots, Dalila demande
  « A7kili 3la projet mte3ek ». Le type de bâtiment (usine, entrepôt, atelier, bureaux) vient du secteur reconnu par
  l'ontologie, des mots du message ou du bouton choisi ; la question d'origine est ensuite reprise. La maquette 3D d'un
  lot sans vitrine réelle utilise ce type (« Entrepôt type · adapté à votre projet »).
- **Comptes** (`backend/app/comptes/`) : connexion uniquement avec **Google** (« Continuer avec Google », OpenID Connect).
  Le jeton d'identité signé par Google est vérifié côté serveur (`google-auth` : signature, émetteur, expiration,
  destinataire), puis une session est ouverte par cookie HttpOnly (jeton de 256 bits, empreinte SHA-256 en base, 30 jours).
  Aucun mot de passe ni numéro de téléphone n'est stocké. À configurer : `auth.google_client_id` dans `config.yaml`
  (identifiant client OAuth « Application Web » de la console Google Cloud, origine autorisée `http://localhost:8000`).
- **Mémoire** : le prénom et le projet du client sont relus au début de chaque nouvelle conversation et mis à jour après
  chaque réponse ; le prénom n'est jamais envoyé à l'IA ni écrit dans le journal anonymisé.
- **Conversations** : comme ChatGPT/Claude, « Nouvelle conversation » et « Mes conversations » (historique visible par son
  seul propriétaire, suppression d'une conversation ou du compte entier).

## Orchestration LangGraph (`backend/app/agent/graphe.py`)

Chaque conversation traverse un graphe d'états LangGraph (`StateGraph`) :

```
START → comprendre → decider ─┬─ accueil, recherche_lots, demarche, marches_publics (orientation),
                              │  connaissances (RAG), budget, comparer_regions, …  (20 nœuds d'action)
                              └──────────────→ rediger → journaliser → END
```

- `comprendre` : langue, concepts de l'ontologie, critères, bouton cliqué, mémoire de la conversation ;
- `decider` : **arête conditionnelle** ; la branche est choisie par des règles et l'ontologie, pas par le LLM
  (même question → même chemin ; les chiffres viennent toujours de la base) ;
- nœuds d'action : un outil métier chacun ; une panne d'un nœud donne une réponse de secours, jamais une erreur brute ;
- `rediger` : traduction verrouillée (chiffres protégés), boutons, voix ; `journaliser` : journal, apprentissage, session.

Un autre graphe : **apprentissage**
(`miner → synonymes → connaissances → réindexer seulement si une publication a passé les contrôles`).
Le chemin suivi apparaît dans chaque réponse (`steps` : « graphe : decider → recherche_lots ») et les schémas
sont affichés dans l'Espace AFI → Fonctionnement technique (Mermaid généré depuis le graphe réel, `/api/admin/graphes`).
Aucune trace n'est envoyée à LangSmith.

## Architecture (modules du cahier des charges, section VI.3)

```
Visiteur (texte / voix)
  │  POST /carte/chatbot                         backend/app/main.py            — module communication
  ▼
Compréhension  app/agent/nlu.py                                         — module langue
  ├─ détection 8 langues + tn/dz/ly + écriture    app/lang/detect.py     (déterministe)
  ├─ arabizi → lettres arabes                     app/lang/arabizi.py
  ├─ concepts de l'ontologie (exact, préfixes,    app/semantic/linker.py — module sémantique
  │   translittération, fautes de frappe)
  ├─ critères chiffrés (m², ha, « 5 alef », DT/m², km, emplois)
  └─ pivot français par Gemini SEULEMENT si les règles échouent (jamais de fait)
Décision + outils  app/agent/agent.py, tools.py                         — module traitement
  ├─ rechercher_lots, lister_zones, comparer_zones, fiche_zone (SQL sur la base AFI)
  ├─ conseil_secteur, zones_proches (SPARQL sur le graphe)               BF20
  ├─ orientation besoin → service (graphe) + fiche service (base de connaissances)  BF22/BF23
  ├─ recherche sémantique fiches + sources (TF-IDF ou embeddings)         BF14/BF17
  └─ préremplir_demande (jamais déposée sans confirmation)               BF11
Rédaction  app/lang/i18n.py (gabarits 8 langues × écritures) + traduction verrouillée (core/numlock.py)
Voix  app/engines/speech.py (Azure ar-TN / ar-DZ / ar-LY…, repli navigateur)                — module voix
Sources  app/sources/reader.py (URL de la configuration seulement, page = donnée)         — module sources
Apprentissage  app/learning/loop.py (+ evaluate.py)                                       — module apprentissage
Administration  frontend/admin.html + /api/admin/*                                        — module administration
```

**Garantie d'exactitude (BNF1, BNF13).** Les faits sont insérés par le code dans des gabarits écrits à l'avance dans
chaque langue : le moteur d'IA ne les voit jamais. Quand un texte de la base (fiche de service) doit être traduit, chaque
chiffre, lien et balise est remplacé par un jeton `⟦F1⟧` ; la traduction est rejetée si un jeton manque ou si un chiffre
apparaît. Résultat mesuré : 100 % des chiffres issus des données, mêmes zones dans les 8 langues.

**Règle « lot disponible ».** `LOT_ETAT = 1 ET LOT_ETAPE = 1` dans une zone visible (`zone_show = 1`) : 679 lots.
Règle déduite et vérifiée sur les 56 lots proposés par Dalila dans `chatbot_logs`. Les vues `carte_v_*` n'étaient pas
dans le dump : à brancher sur la base réelle via `config.yaml` (`database.url`).

## Couverture des besoins

| Réf. | Besoin | Où / comment le vérifier |
|---|---|---|
| BF1 | Détection des 8 langues, tn/dz/ly/ar distingués | `lang/detect.py` ; « n7eb terrain f Sfax » → tunisien |
| BF2 | Tunisien mêlé de français, sans orthographe fixe | « 3andi projet sardine » = « عندي مشروع سردين » (test unitaire) |
| BF3 | Réponse dans la langue ET l'écriture | arabizi → gabarits arabizi ; lettres arabes → droite à gauche |
| BF4 | Fonctions existantes dans les 8 langues | jeu de test : terrain, proximité, prix, services, projet |
| BF5 | Zones cliquables et boutons dans toutes les langues | balises conservées, verrouillées pendant la traduction |
| BF6 / BF24 | Information manquante : contact AFI, rien d'inventé | intention `hors_donnees` / `service_non_couvert`, journalisée |
| BF7 / BF8 / BF9 | Voix : dictée 8 langues, lecture, boutons | micro (WAV → Azure) ; 🔊 ; texte reconnu affiché avant traitement |
| BF10 | Enchaîner des actions | « Lot de 3000 m² près d'un port, moins cher possible » : recherche + proximité + tri prix |
| BF11 | Demande d'acquisition préremplie | bouton « Préparer ma demande » → brouillon → confirmation par le promoteur |
| BF12 | Questions en dialecte mal comprises | back-office, onglet Besoins |
| BF13 | Conversation vocale continue | bouton 🔁 : le micro se relance après chaque réponse lue |
| BF14 / BF15 | Sources par URL de configuration, état, relance, PDF | `config.yaml > sources.urls` ; onglet Sources |
| BF16 | Ontologie OWL/RDF, 9 familles, 8 langues | `semantic/ontology.py` ; export Turtle ; onglet Ontologie |
| BF17 | Compréhension par le sens | « terrain », « plot », « أرض », « 9at3a » → `afi:Lot` |
| BF18 / BF19 | Apprentissage + contrôle automatique | `scripts/demo_learning.py` : 11 contrôles, raisonneur OWL-RL, jeu de test |
| BF20 | Raisonnement sur le graphe | projet de pêche → APIA + zones proches d'un port, avec l'explication |
| BF21 | Journal et annulation a posteriori | onglet Apprentissage, bouton « Annuler » |
| BF22 / BF23 | Guider vers le service ; conditions, pièces, frais, lieu, lien | « La banque me demande un papier… » → 1 question → attestation d'hypothèque (50 DT) |
| BNF4 | Panne d'API : réponse en texte | tout appel externe renvoie `None` en cas d'échec ; aucun message brut |
| BNF8 | Consentement micro, audio non conservé | fenêtre de consentement ; l'audio est supprimé après transcription |
| BNF9 / BNF16 | Pas de clé dans le dépôt, anonymisation | `.env` ignoré ; noms/téléphones/CIN/RNE retirés avant analyse ; colonnes promoteur vidées à l'import |
| BNF14 | Page piégée sans effet | `frontend/demo/page-piegee.html` : consignes cachées ignorées et comptées |
| BNF15 / BNF17 / BNF18 | Versions, mesure avant/après, plusieurs conversations | `data/graph/versions/`, onglet Mesures, contrôle « conversations distinctes » |
| BNF19 | OWL 2, RDF, SPARQL 1.1, libellés avec balise de langue, Turtle | `aeb`, `aeb-Latn`, `arq`, `ayl`… ; requête de test par famille |

Documents : [docs/MESURES.md](docs/MESURES.md) · [docs/API_ET_LICENCES.md](docs/API_ET_LICENCES.md) · [docs/LIMITES.md](docs/LIMITES.md)
