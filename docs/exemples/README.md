# Journaux d'exemple

Ces deux fichiers couvrent les cas particuliers de la spécification. Ils servent de fixtures pour les tests du module `core`.

| Ligne de `journal-2026.csv` | Cas couvert |
| --- | --- |
| 2 | Tranche hors de la période de décembre (30 novembre) |
| 3 à 6 | Journées normales, plusieurs tranches et plusieurs actions |
| 7 | Autre client, même jour que la ligne 6 |
| 8 et 9 | Chevauchement : COMPILATION pendant RECETTE CLIENT, les deux comptent en entier |
| 10 et 11 | Tranche coupée à minuit (finit à 23:59, reprend à 00:00 le lendemain) |
| 12 | Ligne illisible (fin 25:10) : signalée, ignorée, jamais modifiée |
| 13 | Tranche ouverte (fin vide) : chrono en cours ou resté ouvert |
| 14 | Coupure au 31 décembre, suite dans `journal-2027.csv` |

## Résultats attendus

**DUPONT / REFONTE SITE, du 2026-12-01 au 2026-12-31**, avec les tags CALL AVEC LE DSI → RÉUNION, DEV et COMPILATION → DÉVELOPPEMENT, RECETTE CLIENT → RECETTE :

| Date | RÉUNION | DÉVELOPPEMENT | RECETTE | Total jour |
| --- | --- | --- | --- | --- |
| 2026-12-01 | 1:00 | 3:20 | | 4:20 |
| 2026-12-02 | | 5:10 | | 5:10 |
| 2026-12-17 | | 0:40 | 2:30 | 3:10 |
| 2026-12-18 | | 1:29 | | 1:29 |
| 2026-12-19 | | 1:10 | | 1:10 |
| **Total par tag** | **1:00** | **11:49** | **2:30** | **15:19** |
| **Total facturé** | | | | **16 h** |

La ligne illisible du 20 et la tranche ouverte du 21 ne sont pas comptées.

**MARTIN SA / AUDIT SÉCURITÉ, du 2026-12-15 au 2027-01-15** (période à cheval sur deux années, les deux journaux sont lus) : DEV 0:59 le 31 décembre et 0:45 le 1er janvier, total réel 1:44, total facturé 2 h. Le fichier est rangé dans `2027/MARTIN SA/AUDIT SÉCURITÉ/2026-12-15_2027-01-15.xlsx`.
