# API, modèles et bibliothèques : licences et coûts (BNF12)

Coûts indicatifs relevés sur les grilles publiques des fournisseurs ; à confirmer à la date du déploiement.
Chaque moteur est interchangeable dans `config.yaml` sans modifier le code (BNF10).

## Moteurs externes (optionnels)

| Composant | Usage dans Dalila | Licence | Coût estimé | Si absent ou en panne |
|---|---|---|---|---|
| Google Gemini (`gemini-2.5-flash`, repli `-flash-lite`, `2.0-flash`) | Pivot de compréhension quand les règles échouent ; traduction verrouillée des fiches | Commerciale (API Google AI) | Quelques dizaines de dinars par mois au volume actuel (~200 questions/mois) ; traductions mises en cache | Réponse en gabarits 8 langues, fiches en français avec mention |
| Azure Speech : reconnaissance (ar-TN, ar-DZ, ar-LY, fr-FR, en-US, ar-SA, de-DE, tr-TR) | Dictée | Commerciale | ≈ 1 $ / heure audio (palier gratuit : 5 h/mois) | Reconnaissance du navigateur (Web Speech API) |
| Azure Speech : synthèse (ar-TN-ReemNeural, ar-DZ-AminaNeural, ar-LY-ImanNeural…) | Lecture des réponses | Commerciale | ≈ 15 $ / million de caractères (palier gratuit : 0,5 M/mois) | Voix du navigateur ; arabe standard signalé si pas de voix dialectale |
| Ollama (option) | Moteur local de remplacement | MIT (Ollama) + licence du modèle choisi | Gratuit, coût serveur | — |
| OpenStreetMap (tuiles) | Fond de carte de la démonstration | ODbL | Gratuit (usage raisonnable) | La carte Laravel de l'AFI garde son propre fond |

## Bibliothèques embarquées

| Bibliothèque | Usage | Licence |
|---|---|---|
| FastAPI, Uvicorn, Pydantic | Service HTTP | MIT / BSD-3 |
| rdflib | Graphe RDF, SPARQL 1.1, Turtle | BSD-3 |
| owlrl | Raisonneur OWL 2 RL (contrôle de cohérence) | W3C Software License |
| rapidfuzz | Fautes d'orthographe | MIT |
| scikit-learn, numpy | Recherche par le sens (TF-IDF caractères) | BSD-3 |
| httpx | Appels API et lecture des sources | BSD-3 |
| pypdf | Lecture des PDF (sources, cahiers des charges) | BSD-3 |
| PyYAML, python-dotenv | Configuration | MIT / BSD-3 |
| Leaflet 1.9.4 | Carte de démonstration | BSD-2 |
| Noto Kufi Arabic (Google Fonts) | Typographie arabe | OFL 1.1 |

## Modèles ouverts étudiés (cahier des charges, annexe III), non embarqués à ce stade

| Modèle | Intérêt | Licence | Pourquoi pas encore |
|---|---|---|---|
| ESPRIT-Derja-Qwen3-8B-v2 | Rédaction en derja (forme uniquement) | Apache-2.0 | 8 Go de RAM GPU recommandés ; branchable via Ollama (`engines.llm.provider: ollama`) |
| whisper-tn-ct2 | Reconnaissance tunisienne hors ligne | Apache-2.0 | 3-4 s sur 4 cœurs : compatible BNF3, à mesurer avec `scripts/wer.py` |
| linto-asr-ar-tn-0.1 (Vosk) | Reconnaissance tunisienne légère | Apache-2.0 | Code-switching partiel |
| TArC | Arabizi → arabe | CC BY-NC-SA 4.0 | Licence non commerciale : non utilisé ; convertisseur maison à la place |
