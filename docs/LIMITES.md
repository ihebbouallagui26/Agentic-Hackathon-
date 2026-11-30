# Limites connues et travail restant avant la mise en production

**Données.** La démonstration tourne sur une copie SQLite anonymisée du dump du 13 novembre 2026 (colonnes promoteur
vidées). Les 24 vues `carte_v_*` n'étaient pas dans le dump : la règle « lot disponible » (`LOT_ETAT=1 ET LOT_ETAPE=1`,
zone visible) a été déduite des réponses réelles de Dalila et doit être validée par l'AFI, puis la couche
`app/data/db.py` branchée sur MariaDB (lecture seule). Les prix sont lus tels quels : une valeur atypique (ex. 2022 DT/m²
pour Bir El Kassaa 2) est affichée sans correction, à signaler à l'AFI.

**Langue.** La détection des dialectes repose sur des marqueurs pondérés : fiable sur les phrases typiques, plus fragile
sur des messages très courts ou mêlés (algérien et libyen surtout). Mesure à refaire avec de vrais locuteurs ; la boucle
d'apprentissage et le pivot Gemini compensent une partie des erreurs. Les gabarits algériens et libyens couvrent les
messages principaux, les autres reprennent le tunisien (même écriture).

**Traduction des fiches.** Sans clé Gemini, les fiches de service restent en français (signalé au visiteur).
Avec la clé, la traduction est contrôlée (jetons) et mise en cache ; il faut faire relire par l'AFI la traduction des
8 fiches dans les 8 langues (script de préchauffage à ajouter) avant l'ouverture au public.

**Voix.** Les voix Azure ar-TN / ar-DZ / ar-LY sont annoncées mais doivent être jugées à l'écoute ; la reconnaissance
du tunisien réel (code-switching) reste le point le plus incertain : mesurer le WER avec `scripts/wer.py` sur un corpus
de 50 phrases par langue. La conversation continue détecte la fin de phrase par le silence (seuil fixe).

**Apprentissage.** Les synonymes sont appris de façon sûre (preuves multiples, 11 contrôles, annulation). L'apprentissage
de connaissances complètes reste prudent : il ne publie qu'un extrait de source configurée. Le seuil de 3 conversations
distinctes est réglable ; en production, l'identifiant de session devrait être lié à un appareil pour limiter les abus.

**Ontologie.** 9 familles, ~1 500 libellés ; à enrichir avec les 437 activités `par_activite_nat` (non présentes dans le
dump) pour relier finement les activités autorisées/interdites des cahiers des charges de zone. Les 26 cahiers des
charges PDF sont des scans : une étape d'OCR arabe/français est nécessaire pour en extraire les activités admises.

**Sécurité.** Jeton d'administration unique (à remplacer par l'authentification Laravel et des rôles), limitation de
débit en mémoire (à porter sur Nginx/Redis), CORS à restreindre au domaine de la carte, HTTPS obligatoire pour le micro.
Tests d'intrusion et revue des journaux (données anonymisées) à faire avant mise en ligne.

**Exploitation.** Prévoir : service systemd, sauvegarde de `data/agent.db` et des versions du graphe, relecture
hebdomadaire des sources (cron sur `POST /api/admin/sources/relire`), supervision de `/api/health`.
