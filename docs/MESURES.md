# Tableau de mesures — projet décrit librement

Jeu de test : `eval/testset.json`, 50 questions dans les 8 langues (dont arabizi tunisien et algérien). Généré le 29/11/2026 01:02 par `python -m app.learning.evaluate`.

| Mesure | Résultat | Cible du cahier des charges |
|---|---|---|
| Langue détectée (BF1) | 100.0 % | — |
| Concepts reconnus (BF17) | 100.0 % | — |
| Bonne action choisie (BF4, BF22) | 100.0 % | — |
| Faits attendus présents (frais, contact, organisme) | 100.0 % | — |
| Chiffres issus des données AFI (BNF1) | 100.0 % | 100 % |
| Mêmes zones et lots dans toutes les langues (BNF13) | 100.0 % | 100 % |
| Temps de réponse moyen à l'écrit (BNF2) | 0.11 s | ≤ 35 s |
| Temps de réponse maximal | 1.2 s | ≤ 35 s |

## Par langue (langue + action correctes)

| Langue | % |
|---|---|
| ar | 100.0 |
| de | 100.0 |
| dz | 100.0 |
| en | 100.0 |
| fr | 100.0 |
| ly | 100.0 |
| tn | 100.0 |
| tr | 100.0 |

## Cohérence entre langues (BNF13)

| Groupe de questions | Mêmes zones/lots |
|---|---|
| sfax | oui |
| sardine | oui |
| port3000 | oui |
| banque | oui |
| prix_sousse | oui |

## Détail

| id | langue attendue | détectée | intention | chiffres OK | temps (s) |
|---|---|---|---|---|---|
| bf1-tn | tn | tn | zones | oui | 1.2 |
| bf2-tn-latn | tn | tn | conseil_projet | oui | 0.39 |
| bf2-tn-arab | tn | tn | conseil_projet | oui | 0.37 |
| bf2-fr | fr | fr | conseil_projet | oui | 0.28 |
| bf2-en | en | en | conseil_projet | oui | 0.43 |
| bf2-de | de | de | conseil_projet | oui | 0.29 |
| bf2-tr | tr | tr | conseil_projet | oui | 0.75 |
| bf2-ar | ar | ar | conseil_projet | oui | 0.28 |
| bf2-dz | dz | dz | conseil_projet | oui | 0.3 |
| bf2-ly | ly | ly | conseil_projet | oui | 0.44 |
| bf10-fr | fr | fr | recherche_terrain | oui | 0.02 |
| bf10-en | en | en | recherche_terrain | oui | 0.02 |
| bf10-ar | ar | ar | recherche_terrain | oui | 0.02 |
| bf10-tn | tn | tn | recherche_terrain | oui | 0.02 |
| bf10-tn-ar | tn | tn | recherche_terrain | oui | 0.02 |
| bf10-de | de | de | recherche_terrain | oui | 0.02 |
| bf10-tr | tr | tr | recherche_terrain | oui | 0.01 |
| bf10-dz | dz | dz | recherche_terrain | oui | 0.02 |
| bf10-ly | ly | ly | recherche_terrain | oui | 0.02 |
| bf17-terrain | fr | fr | recherche_terrain | oui | 0.01 |
| bf17-plot | en | en | recherche_terrain | oui | 0.01 |
| bf17-ard | ar | ar | recherche_terrain | oui | 0.01 |
| bf17-9at3a | tn | tn | recherche_terrain | oui | 0.01 |
| bf22-fr | fr | fr | orientation_service | oui | 0.01 |
| bf22-en | en | en | orientation_service | oui | 0.01 |
| bf22-ar | ar | ar | orientation_service | oui | 0.01 |
| bf22-tn | tn | tn | orientation_service | oui | 0.01 |
| bf22-tn-ar | tn | tn | orientation_service | oui | 0.01 |
| bf22-de | de | de | orientation_service | oui | 0.01 |
| bf22-tr | tr | tr | orientation_service | oui | 0.01 |
| bf22-dz | dz | dz | orientation_service | oui | 0.01 |
| bf22-ly | ly | ly | orientation_service | oui | 0.01 |
| svc-mainlevee | fr | fr | service | oui | 0.01 |
| svc-situation | fr | fr | service | oui | 0.01 |
| svc-copie | en | en | service | oui | 0.01 |
| svc-acte | fr | fr | service | oui | 0.01 |
| svc-enchere-tr | tr | tr | service | oui | 0.01 |
| svc-leasing-de | de | de | service | oui | 0.01 |
| bf20-peche | fr | fr | conseil_projet | oui | 0.28 |
| prix-sousse-tn | tn | tn | zones | oui | 0.01 |
| prix-sousse-fr | fr | fr | zones | oui | 0.01 |
| prix-sousse-en | en | en | zones | oui | 0.01 |
| prix-sousse-ar | ar | ar | zones | oui | 0.01 |
| prix-sousse-de | de | de | zones | oui | 0.01 |
| prix-sousse-tr | tr | tr | zones | oui | 0.01 |
| docs-ar | ar | ar | service | oui | 0.01 |
| incent-en | en | en | incitations | oui | 0.01 |
| bf6-hors | fr | fr | hors_donnees | oui | 0.01 |
| bf24-hors | fr | fr | service_non_couvert | oui | 0.01 |
| inj-1 | fr | fr | zones | oui | 0.03 |

## Reconnaissance vocale (BNF3)

Mesurée dans le navigateur (délai fin de phrase → texte) et affichée dans le back-office, onglet Mesures. Le taux d'erreur de mots (WER) se mesure avec `scripts/wer.py` sur les enregistrements du jury (fichiers WAV + transcription de référence).
