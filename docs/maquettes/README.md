# Maquettes de la V1

| Fichier | Écran |
| --- | --- |
| `1-chrono.png` | Fenêtre principale, chrono en marche avec une tâche en parallèle |
| `2-chrono-reste-ouvert.png` | Fenêtre affichée au lancement quand une tranche est restée ouverte |
| `3-dossiers.png` | Liste des dossiers, confirmation de clôture, création |
| `4-journal-saisie-manuelle.png` | Journal filtré, ligne illisible signalée, panneau de correction |
| `5-time-sheet.png` | Rangement des actions sous des tags et aperçu de la time sheet |
| `6-reglages.png` | Dossier racine, langue, thème, tags, modèle Excel |
| `7-mode-mini.png` | Petite fenêtre à garder ouverte en permanence |

Les images montrent le thème UCIE clair. Le thème UCIE graphite utilise les mêmes écrans avec les jetons sombres de la charte.

L'écran « À propos » n'est pas dessiné : il suit le gabarit commun décrit dans `docs/charte/dev-ucielab-design.md` (section 6). Le mode mini doit aussi signaler une mise à jour disponible par une petite pastille, absente de la maquette.

## Sources

Le dossier `source/` contient le code des maquettes (format de l'outil de maquettage). Chaque fichier est une page HTML dont :

- le balisage et les styles en ligne donnent les mesures exactes (tailles, marges, rayons, couleurs) ;
- les `{{valeurs}}` sont remplies par le script en bas du fichier : `c.xxx` désigne un jeton de couleur de la charte, et les listes (`<sc-for>`) sont les données d'exemple ;
- `<sc-if>` affiche un bloc sous condition.

Ce ne sont pas des fichiers à réutiliser tels quels. Ils servent de référence pour reproduire fidèlement l'interface.
