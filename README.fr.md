<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/logo-dark.png">
    <img src="docs/assets/logo-light.png" alt="OpenTKeeper" width="420">
  </picture>
</p>

<p align="center"><strong>Le temps passé pour chaque client, du chrono à la time sheet.</strong></p>

<p align="center">
OpenTKeeper est un chrono de bureau pour macOS. Il mesure le temps passé par dossier client et par action, le garde dans des fichiers texte que vous pouvez ouvrir sans lui, et en tire des time sheets Excel dans votre propre modèle. Si vous avez plusieurs Mac, un portable et un poste fixe par exemple, vous pouvez les synchroniser à travers Dropbox, sans compte à créer ni serveur à installer. Et depuis un iPhone, vous pouvez lancer et arrêter le chrono.
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/licence-MIT-18181b?style=flat-square" alt="Licence MIT"></a>
  <img src="https://img.shields.io/badge/python-3.11%2B-18181b?style=flat-square&logo=python&logoColor=white" alt="Python 3.11+">
  <img src="https://img.shields.io/badge/macOS-Apple%20Silicon-18181b?style=flat-square&logo=apple&logoColor=white" alt="macOS, Apple Silicon">
  <a href="https://github.com/nj376/opentkeeper/actions/workflows/tests.yml"><img src="https://img.shields.io/github/actions/workflow/status/nj376/opentkeeper/tests.yml?style=flat-square&label=tests" alt="Tests"></a>
  <a href="https://github.com/nj376/opentkeeper/releases"><img src="https://img.shields.io/github/v/release/nj376/opentkeeper?style=flat-square&color=18181b" alt="Dernière version"></a>
</p>

<p align="center">
  <a href="#démarrer">Démarrer</a> ·
  <a href="#mesurez-sans-y-penser">Fonctions</a> ·
  <a href="#le-journal">Le journal</a> ·
  <a href="#le-modèle-excel">Le modèle Excel</a> ·
  <a href="#mises-à-jour">Mises à jour</a> ·
  <a href="#fonctionnement">Fonctionnement</a>
</p>

<p align="center"><a href="README.md">English</a> | <strong>Français</strong></p>

<p align="center">
  <img src="docs/assets/fr/timer.png" alt="L'écran Chrono, avec une tâche en parallèle" width="100%">
</p>

<p align="center"><em>Un dossier, une action, Start.</em></p>

---

## Qu'est-ce que OpenTKeeper ?

Quand on travaille pour plusieurs clients, les heures s'éparpillent : un appel ici, une heure de développement là, une compilation qui tourne en fond. À la fin du mois, il faut tout reconstituer de mémoire, dossier par dossier, avant de pouvoir facturer.

OpenTKeeper tient ce compte au fil de l'eau. Vous choisissez un dossier, vous tapez ce que vous faites, vous cliquez sur Start. À la fin du mois, chaque action est rangée sous un tag et la time sheet sort dans Excel, avec votre logo.

Il a été écrit pour **macOS** et testé sur un Mac Apple Silicon (macOS 26). Les Mac Intel n'ont pas été testés. Windows et Linux ne sont pas pris en charge. L'interface existe en français et en anglais.

## Mesurez sans y penser.

*Un chrono qui sait se faire oublier.*

<p align="center"><img src="docs/assets/fr/mini.png" alt="Le mode mini" width="360"></p>

- **Start, Pause, Stop →** un seul chrono principal, avec les actions déjà utilisées sur le dossier proposées pendant la saisie.
- **Tâches en parallèle →** une compilation ou un export peut tourner à côté du travail principal. Les deux comptent en entier.
- **Mode mini →** une petite fenêtre qui peut rester au premier plan.
- **Chrono resté ouvert →** si vous avez oublié d'arrêter, ou laissé tourner l'autre Mac, OpenTKeeper vous demande quoi faire au lieu de deviner.

## Lancez le chrono depuis votre iPhone.

*Le même journal, dans la poche.*

<p align="center"><img src="docs/assets/fr/phone.png" alt="La version téléphone, prête puis en cours" width="560"></p>

- **Start et Stop →** choisissez un dossier et une action, ou relancez une tranche du jour. Stop arrête aussi un chrono lancé sur un Mac.
- **Chrono oublié →** s'il date d'un autre jour, la page demande l'heure de fin réelle.
- **Sans réseau →** la page s'ouvre et montre la dernière lecture. Pour lancer ou arrêter, il faut du réseau.
- **Le reste sur le Mac →** corrections, tâches en parallèle, clôture et time sheets.

C'est une page web à ajouter à l'écran d'accueil, pas une application de l'App Store. Elle demande [une mise en place](#sur-un-iphone), à faire une seule fois.

## Corrigez ce qui doit l'être.

*Chaque tranche de temps reste visible et modifiable.*

<img src="docs/assets/fr/journal.png" alt="L'écran Journal" width="100%">

- **Saisie manuelle →** ajoutez une tranche oubliée, ou corrigez ses heures, son dossier ou son action.
- **Lignes illisibles →** signalées avec leur numéro de ligne, jamais modifiées ni supprimées dans votre dos.
- **Après minuit →** une tranche qui passe minuit est coupée en deux lignes, une par jour.

## Voyez votre charge de travail.

*Toute l'année sur une seule carte, une case par jour.*

<img src="docs/assets/fr/activity.png" alt="L'écran Activité" width="100%">

- **En un coup d'œil →** plus la case est foncée, plus la journée est chargée. Un point rouge signale 8 h et plus.
- **Par client et par dossier →** cliquez sur une ligne pour voir sa carte, puis ses dossiers et ses actions.
- **Jusqu'à la tranche →** cliquez sur un jour pour son détail, puis ouvrez-le dans le Journal.

## Clôturez un dossier proprement.

*De la création à la dernière time sheet.*

<img src="docs/assets/fr/projects.png" alt="L'écran Dossiers" width="100%">

- **Par client →** chaque dossier affiche son cumul, toutes années confondues.
- **Clôture →** arrête les chronos, génère la dernière time sheet, puis retire le dossier du chrono. Son temps reste dans le journal, l'export reste possible, et **Rouvrir** remet le dossier dans le chrono.
- **Heures oubliées →** le temps qui ne figure dans aucune time sheet définitive est signalé.

## Facturez le bon total.

*Un fichier Excel par dossier et par période.*

<img src="docs/assets/fr/timesheet.png" alt="L'écran Time sheets" width="100%">

- **Tags →** rangez chaque action sous un tag une seule fois. Les time sheets suivantes s'en souviennent.
- **Temps exact →** les jours et les tags sont comptés à la minute. Seul le total général est arrondi, à l'heure supérieure.
- **Votre période →** le mois dernier, ce mois-ci, ou les dates de votre choix.
- **Votre fichier →** une time sheet existante n'est jamais remplacée sans vous demander.

<img src="docs/assets/fr/customize.png" alt="L'écran Personnaliser la time sheet" width="100%">

- **Votre présentation →** logo, couleur, textes, détail des actions, récapitulatif par tag, zone de signature. L'aperçu suit chaque changement.

## Démarrer

```bash
brew install pipx                                      # pipx, une seule fois
pipx install git+https://github.com/nj376/opentkeeper  # OpenTKeeper
opentkeeper                                            # lancer l'appli
```

| Plateforme | État | Remarque |
|---|---|---|
| macOS (Apple Silicon) | Pris en charge | Testé sous macOS 26. |
| macOS (Intel) | Non testé | Vos retours sont bienvenus dans les issues. |
| Windows, Linux | Non pris en charge | |

### Votre premier passage en trois étapes

**1. Choisissez le dossier.** OpenTKeeper propose `~/Dropbox/OpenTKeeper` si vous avez Dropbox. Tout autre dossier convient, sans synchronisation entre Mac.

**2. Créez un dossier client.** Un client et un nom de dossier, dans l'écran Dossiers.

**3. Cliquez sur Start.** Revenez au Chrono, tapez une action, et c'est parti.

### Sur un second Mac

Installez OpenTKeeper, puis choisissez le même dossier Dropbox. Utilisez un seul Mac à la fois : travailler sur les deux en même temps peut créer des copies en conflit dans Dropbox. OpenTKeeper les signale et ne les compte pas dans les totaux.

### Sur un iPhone

La version téléphone est une page web qui parle directement à votre Dropbox, sans serveur entre les deux. Chacun publie la sienne : celle de l'auteur est liée à sa propre app Dropbox. La mise en place demande un compte GitHub et un compte Dropbox.

**1. Copiez le dépôt.** Faites un fork d'OpenTKeeper. Dans **Settings**, **Pages**, choisissez **GitHub Actions** comme source. Votre page aura l'adresse `https://VOTRE-COMPTE.github.io/opentkeeper/`.

**2. Créez une app Dropbox.** Sur [dropbox.com/developers/apps](https://www.dropbox.com/developers/apps), choisissez **Scoped access**, puis **App folder**. Dans **Permissions**, cochez `files.content.read` et `files.content.write`, puis validez avec **Submit**. Dans **Settings**, ajoutez l'adresse de votre page aux **Redirect URIs**, avec la barre finale.

**3. Reliez les deux.** Dans votre fork, écrivez l'**App key** dans `mobile/config.js`. Elle est publique. L'**App secret** ne sert pas : ne le mettez jamais dans le dépôt. Lancez ensuite le workflow **mobile** dans l'onglet **Actions**.

**4. Connectez l'iPhone.** Ouvrez votre page dans Safari, touchez **Partager**, puis **Sur l'écran d'accueil**. Ouvrez-la depuis l'écran d'accueil et connectez-vous à Dropbox à cet endroit.

**5. Déplacez vos données.** Dropbox a créé un dossier au nom de votre app, dans `Dropbox/Applications` ou `Dropbox/Apps`. Fermez OpenTKeeper sur tous vos Mac, faites une copie de sauvegarde, déplacez-y le contenu de votre dossier OpenTKeeper, puis choisissez ce nouvel emplacement dans les Réglages de chaque Mac.

La page n'a accès qu'à ce dossier, pas au reste de votre Dropbox. **Toute autre page publiée sous la même adresse `github.io` pourrait lire l'autorisation gardée dans le téléphone** : si vous en publiez d'autres, donnez à celle-ci son propre nom de domaine. En cas de perte du téléphone, retirez l'accès dans les applications connectées de votre compte Dropbox.

Testé sur un iPhone. Android n'a pas été testé.

### Prérequis

macOS, Python 3.11 ou plus, et [pipx](https://pipx.pypa.io). Excel, ou toute application qui ouvre les fichiers `.xlsx`, pour lire les time sheets.

## Le journal

Un fichier texte par année, `journal-2026.csv`, une ligne par tranche de temps :

```
client;dossier;action;date;debut;fin
DUPONT;REFONTE SITE;CALL AVEC LE DSI;2026-12-01;09:00;10:00
DUPONT;REFONTE SITE;DEV;2026-12-01;10:15;12:35
DUPONT;REFONTE SITE;DEV;2026-12-21;14:00;
```

- Colonnes : client, dossier, action, date, début, fin. Le séparateur est le point-virgule.
- Les libellés sont en majuscules. Les dates s'écrivent `AAAA-MM-JJ`, les heures `HH:MM`.
- Une fin vide signifie que le chrono tourne.
- Vous pouvez modifier le fichier à la main : OpenTKeeper le relit avant chaque changement.

`dossiers.json` contient les dossiers et les périodes déjà exportées, `tags.json` les tags et les actions qui y sont rangées.

## Le modèle Excel

Dans **Time sheets**, cliquez sur **Personnaliser** : logo, coordonnées, couleur, police, textes, détail des actions, récapitulatif par tag, zone de signature, format des dates et des durées. L'aperçu suit chaque changement. OpenTKeeper en fait un fichier `modele-timesheet.xlsx` dans votre dossier, commun à tous vos clients.

Pour aller plus loin, ouvrez ce fichier dans Excel et gardez ces repères là où vous voulez les valeurs :

| Repère | Remplacé par |
|---|---|
| `{{client}}`, `{{dossier}}` | Client et dossier |
| `{{periode_debut}}`, `{{periode_fin}}` | Premier et dernier jour de la période |
| `{{jour}}` | Le jour. Tout ce qui va de cette ligne à `{{total_jour}}` est répété pour chaque jour travaillé. |
| `{{tag}}` | Le tag. Sa ligne est répétée pour chaque tag du jour. |
| `{{duree}}` | Temps de ce jour pour ce tag |
| `{{total_jour}}` | Total du jour, sur sa propre ligne |
| `{{action}}`, `{{duree_action}}` | Facultatif, sur la ligne qui suit `{{tag}}` : chaque action du tag et son temps |
| `{{recap_tag}}`, `{{recap_duree}}` | Facultatif, sous les jours : chaque tag et son temps sur la période |
| `{{total_reel}}`, `{{total_facture}}` | Total exact, total facturé |

Les images placées dans la feuille sont conservées. Les zones de texte, les formes, les graphiques et les images d'en-tête ne le sont pas : OpenTKeeper vous prévient si votre modèle en contient. Un modèle modifié dans Excel n'est jamais remplacé sans votre accord, et une copie en est gardée.

## Mises à jour

OpenTKeeper demande à GitHub quelle est la dernière version, au plus une fois par jour. C'est une requête anonyme, sans aucune donnée de votre journal, que vous pouvez désactiver dans les Réglages. **Rien ne s'installe tout seul** : un bandeau affiche la commande à lancer.

```bash
pipx upgrade opentkeeper
```

## Documentation

| Je veux... | Par où commencer |
|---|---|
| Installer OpenTKeeper | [Démarrer](#démarrer) |
| L'utiliser sur deux Mac | [Sur un second Mac](#sur-un-second-mac) |
| Lancer le chrono depuis mon iPhone | [Sur un iPhone](#sur-un-iphone) |
| Lire ou modifier mes données sans l'appli | [Le journal](#le-journal) |
| Mettre mon logo sur les time sheets | [Le modèle Excel](#le-modèle-excel) |
| Comprendre comment ça marche | L'écran **Aide**, ou le bouton **Aide** de chaque écran |
| Le désinstaller | [Fichiers et désinstallation](#fichiers-et-désinstallation) |

## Fonctionnement

```
┌────────────────────────────── OpenTKeeper ───────────────────────────────┐
│                                                                          │
│  Interface   HTML, CSS, JavaScript  (fenêtre macOS par pywebview)        │
│      │                                                                   │
│      ▼                                                                   │
│  api.py      le pont, sans règle métier                                  │
│      │                                                                   │
│      ▼                                                                   │
│  core/       journal, chrono, totaux, tags, time sheets, mises à jour    │
│                                                                          │
└──────────────────────────────────────────────────────────────────────────┘
       │                                  │
       ▼                                  ▼
┌───────────────────────── Dropbox / OpenTKeeper ──────────────────────────┐
│                                                                          │
│  journal-YYYY.csv                  2026/CLIENT/DOSSIER/*.xlsx            │
│  dossiers.json, tags.json          modele-timesheet.xlsx                 │
│                                                                          │
└──────────────────────────────────────────────────────────────────────────┘
```

| Couche | Technologie |
|---|---|
| Interface | HTML, CSS et JavaScript écrits à la main, sans framework |
| Fenêtre | pywebview |
| Règles | Python, dans `opentkeeper/core`, testé sans l'interface |
| Excel | openpyxl, Pillow |
| Téléphone | Une page web, dans `mobile/`, qui parle à Dropbox. Ses quelques règles sont comparées à celles du Mac par les tests |
| Données | Fichiers CSV et JSON, pas de base de données |

Pour travailler sur le code :

```bash
git clone https://github.com/nj376/opentkeeper
cd opentkeeper
python3 -m venv .venv
.venv/bin/pip install -e ".[test]"
.venv/bin/pytest
```

## Fichiers et désinstallation

- Vos données : le dossier que vous avez choisi, par exemple `~/Dropbox/OpenTKeeper`.
- Les réglages de ce Mac (langue, thème, taille du texte, durée d'une journée, dossier) : `~/Library/Application Support/OpenTKeeper/config.json`.

```bash
pipx uninstall opentkeeper   # vos données et vos réglages restent en place
```

## Pourquoi « OpenTKeeper » ?

Un timekeeper, en anglais, c'est la personne qui tient le chronomètre. Le T, c'est le temps. Open, c'est le code, et vos fichiers, qui restent lisibles sans l'appli.

## Licence

OpenTKeeper est distribué sous [licence MIT](LICENSE), (c) 2026 Philippe Buschini. Il est fourni « tel quel », sans garantie. Il n'est affilié ni à Dropbox ni à Microsoft.
