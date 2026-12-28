# OpenTKeeper : spécification de la V1

OpenTKeeper est un chrono de bureau pour macOS. Il mesure le temps passé par dossier client et par action, et il produit des time sheets Excel. Ce document est la référence fonctionnelle complète de la V1.

Documents liés :

- `CLAUDE.md` : règles de travail permanentes ;
- `docs/maquettes/` : maquettes des écrans (images PNG, et sources HTML dans `source/`) ;
- `docs/charte/` : charte graphique U-CIE Labs et règles de rédaction du README ;
- `docs/exemples/` : un journal d'exemple qui couvre les cas particuliers.

---

## 1. Principes non négociables

- **Python uniquement.** Python 3.11 ou plus. Pas de Node.js, pas de npm, pas de framework JS. Le HTML, le CSS et le JavaScript de l'interface sont écrits à la main et embarqués dans le paquet.
- **Des fichiers texte, pas de base de données.** Toutes les données vivent dans des fichiers lisibles et modifiables à la main (CSV et JSON).
- **Synchronisation par Dropbox, rien d'autre.** Pas de Git, pas de serveur, pas de compte. Le dossier racine est simplement placé dans la Dropbox de l'utilisateur.
- **Ne jamais perdre une donnée.** L'appli ne supprime jamais une ligne sans confirmation explicite, et n'écrase jamais une modification faite à la main dans un fichier.
- **Le calcul est séparé de l'interface.** Toute la logique (lecture du journal, totaux, arrondi, génération Excel) vit dans un module `core` sans aucune dépendance à l'interface, testable seul. La version téléphone en reprend quelques règles, voir section 11.

Hors périmètre de la V1 : renommage d'un client ou d'un dossier depuis l'appli, export PDF, travail simultané sur deux Mac.

## 2. Vocabulaire

| Notion | Définition |
| --- | --- |
| Client | Un nom, par exemple DUPONT |
| Dossier | Un client + un nom de dossier, par exemple DUPONT / REFONTE SITE. Peut s'étaler sur plusieurs années |
| Action | Un libellé libre saisi au lancement du chrono, par exemple DEV ou CALL AVEC LE DSI. Il sert aussi de commentaire |
| Tranche | Une ligne du journal : un dossier, une action, une date, un début, une fin |
| Tag | Une catégorie fixe (RÉUNION, DÉVELOPPEMENT…) attribuée aux actions au moment de générer une time sheet |

Règles de saisie :

- Client, dossier, action et tag sont **convertis automatiquement en majuscules** à la saisie (`str.upper()`, accents conservés : « réunion » devient « RÉUNION »). Espaces en début et en fin supprimés.
- Le **point-virgule est interdit** dans ces quatre champs. L'interface le refuse avec un message clair.

## 3. Stockage

Au premier lancement, l'utilisateur choisit un dossier racine existant ou en crée un (proposer `~/Dropbox/OpenTKeeper` par défaut s'il existe un dossier `~/Dropbox`). Le chemin choisi est mémorisé localement sur chaque Mac, hors du dossier racine (dans `~/Library/Application Support/OpenTKeeper/config.json`), avec la langue et le thème si on préfère les garder par machine.

```
OpenTKeeper/
├── journal-2026.csv          un journal par année, tous conservés
├── journal-2027.csv
├── dossiers.json             clients et dossiers, état actif ou clôturé, date de dernière time sheet
├── tags.json                 liste des tags et associations action → tag
├── modele-timesheet.xlsx     modèle Excel unique, modifiable par l'utilisateur
├── timesheet.json            choix faits dans l'écran « Personnaliser la time sheet »
├── logo-timesheet.png        logo choisi dans cet écran
└── 2026/
    └── DUPONT/
        └── REFONTE SITE/
            ├── 2026-11-01_2026-11-30.xlsx
            └── 2026-12-01_2026-12-31.xlsx
```

L'arborescence `année/CLIENT/DOSSIER/` ne contient que les time sheets générées. Une time sheet à cheval sur deux années est rangée dans l'année de **fin** de période.

### 3.1 Le journal

CSV, séparateur `;`, UTF-8 sans BOM, fins de ligne `\n`, une ligne d'en-tête :

```csv
client;dossier;action;date;debut;fin
DUPONT;REFONTE SITE;CALL AVEC LE DSI;2026-12-21;09:15;10:05
DUPONT;REFONTE SITE;DEV;2026-12-21;10:20;12:30
DUPONT;REFONTE SITE;DEV;2026-12-21;14:00;
```

- Date `AAAA-MM-JJ`, heures `HH:MM` (pas de secondes).
- **Une fin vide = une tranche ouverte** (un chrono qui tourne). C'est ce qui permet à l'autre Mac de la voir.
- Une tranche est rangée dans le journal de l'année de sa date.
- **Minuit** : une tranche qui passe minuit est coupée en deux lignes, l'une finit à `23:59`, l'autre commence à `00:00` le lendemain. Le 31 décembre, la seconde va dans le journal de l'année suivante.
- **Correction** : l'appli réécrit la ligne en place. Pas d'historique des corrections (l'historique de versions de Dropbox suffit).
- **Tolérance** : une ligne illisible (mauvais nombre de champs, date ou heure invalide, fin avant début) est signalée avec son numéro de ligne, ignorée dans les calculs, et **jamais supprimée ni réécrite** automatiquement.
- **Relecture** : avant chaque écriture, l'appli vérifie la date de modification du fichier et le relit s'il a changé (correction à la main ou synchro Dropbox). Elle relit aussi à intervalle régulier (toutes les 10 secondes environ) pour rafraîchir l'affichage.
- **Écriture sûre** : écrire dans un fichier temporaire du même dossier, puis remplacer l'original par `os.replace`. Un ajout de ligne simple peut se faire en mode append, à condition de vérifier d'abord que le fichier se termine par `\n`.

### 3.2 `dossiers.json` et `tags.json`

Formats JSON simples et indentés, lisibles à la main. Propose une structure dans le plan. Il faut au minimum :

- pour chaque dossier : client, nom, état (`actif` ou `cloture`), date de création, date de clôture éventuelle, date de fin de la dernière time sheet générée ;
- la liste des tags, et un dictionnaire `action → tag` (clé = libellé d'action en majuscules, toutes affaires confondues).

## 4. Comportement du chrono

| Geste | Effet dans le journal |
| --- | --- |
| Start | Nouvelle ligne avec le début, fin vide |
| Pause | La fin de la ligne en cours est remplie |
| Reprise | Nouvelle ligne, même dossier, même action, fin vide |
| Stop | La fin est remplie, le chrono revient au repos |
| Lancer une action en parallèle | Nouvelle ligne indépendante, sur le même dossier ou un autre, avec ses propres Pause et Stop |

- Le journal est écrit **à chaque geste**, pas seulement à l'arrêt.
- Le « temps depuis Start » affiché est celui de la tranche en cours (il repart de zéro après une reprise). Les compteurs « aujourd'hui », « mois » et « cumul du dossier » additionnent les tranches fermées et les tranches ouvertes jusqu'à maintenant.
- **Chevauchements autorisés** : deux tranches qui se recouvrent comptent chacune en entier (1 h de DEV pendant 1 h de COMPILATION = 2 h).
- Une pause n'a pas de durée maximale. Si l'utilisateur quitte l'appli avec un chrono en marche, la tranche reste ouverte dans le journal.

### 4.1 Chrono resté ouvert

Au lancement, puis à chaque relecture du journal, l'appli cherche les tranches ouvertes qu'elle n'a pas lancées elle-même pendant cette session. Pour chacune, elle affiche une fenêtre (maquette 2) avec le dossier, l'action, l'heure de départ et la durée écoulée, et trois choix :

1. le chrono tourne vraiment, ne rien changer ;
2. arrêter maintenant ;
3. indiquer la date et l'heure de fin réelles (la durée calculée s'affiche, et la coupure à minuit s'applique si besoin).

Le bouton « Plus tard » ferme la fenêtre sans rien changer.

### 4.2 Saisie manuelle et correction

Une même fenêtre (maquette 4) sert à corriger une tranche existante, à en ajouter une oubliée, ou à la supprimer (après confirmation). Champs : dossier, action, date, début, fin. Si la tranche chevauche une autre tranche, l'appli le signale **sans bloquer**.

## 5. Dossiers

- Créer : client (choisi dans la liste ou nouveau) + nom de dossier. Refuser un doublon client + dossier actif.
- Modifier : en V1, seuls des champs secondaires sont modifiables (aucun renommage, voir hors périmètre).
- **Clôturer** (maquette 3) : confirmation qui décrit les conséquences, puis, dans l'ordre :
  1. arrêter les chronos en cours sur ce dossier ;
  2. générer la dernière time sheet, de la fin de la précédente time sheet du dossier (ou de sa première tranche) jusqu'à aujourd'hui ;
  3. passer le dossier à l'état `cloture`, ce qui le retire des listes du chrono.
- Un dossier clôturé reste visible dans l'onglet « Clôturés » et on peut toujours en générer une time sheet.
- **Rouvrir** : depuis l'onglet « Clôturés », sans confirmation. Le dossier redevient `actif`, sa date de clôture est effacée, ses tranches et l'historique de ses time sheets ne changent pas.

## 6. Time sheet

Générée à la demande (maquette 5) pour un dossier et une période (mois dernier, mois en cours ou dates libres), et automatiquement à la clôture.

### 6.1 Calcul

1. Lire tous les journaux qui couvrent la période et garder les tranches fermées du dossier.
2. Attribuer un tag à chaque action. Les associations connues de `tags.json` sont reprises. Les actions nouvelles doivent être rangées par l'utilisateur, sous un tag existant ou un nouveau tag créé sur place. Pas de liste de tags de départ. Les associations sont enregistrées.
3. Additionner les durées par jour et par tag, **en minutes exactes**.
4. Seul le **total de la période** est arrondi, à l'heure supérieure : toute heure commencée est due.

| Total réel | Total facturé |
| --- | --- |
| 6 h 00 | 6 h |
| 6 h 10 | 7 h |
| 6 h 35 | 7 h |

Les totaux par jour et par tag restent exacts. Écris des tests unitaires pour ces exemples, pour les chevauchements, pour une période à cheval sur deux années et pour les lignes illisibles.

### 6.2 Contenu de la feuille

Un bloc par jour travaillé : la date, une ligne par tag utilisé ce jour-là (par ordre alphabétique) avec sa durée, puis le total du jour, décalé dans la colonne suivante. En bas, une ligne « TOTAL » et une ligne « FACTURÉ ». Les tags ne sont pas en colonnes : la feuille reste lisible quel que soit leur nombre.

```
21/12/2026
   ANALYSE          00:01
   RÉUNION          01:00
                             01:01
22/12/2026
   ANALYSE          00:50
   RÉUNION          01:00
   VISIO            02:00
                             03:50

TOTAL                        04:51
FACTURÉ                      05:00
```

Les durées sont écrites comme de vraies durées Excel (fraction de jour, format `hh:mm`, ou `[h]:mm` à partir de 24 h), pas comme du texte. Exception : le total facturé, toujours entier, est écrit comme un nombre d'heures (format `00":00"`), car l'aperçu de macOS affiche mal les durées de plus de 24 h.

### 6.3 Modèle Excel

- Un seul modèle, `modele-timesheet.xlsx`, à la racine. S'il est absent, l'appli en crée un par défaut, sobre, et le signale.
- L'écran « Personnaliser la time sheet » (6.4) le fabrique. L'utilisateur peut aussi le modifier dans Excel (logo, couleurs, polices, mise en page). L'appli le remplit avec **openpyxl** en conservant sa mise en forme.
- Repères à remplacer dans les cellules : `{{client}}`, `{{dossier}}`, `{{periode_debut}}`, `{{periode_fin}}`, `{{total_reel}}`, `{{total_facture}}`.
- Repères facultatifs : `{{action}}` et `{{duree_action}}`, sur la ligne qui suit `{{tag}}`, recopiée pour chaque action du tag ; `{{recap_tag}}` et `{{recap_duree}}`, sous le bloc jour, sur une ligne recopiée pour chaque tag de la période.
- Une durée dont la cellule a un format décimal (`0.00`) est écrite en heures (7,50), sinon comme une durée Excel (07:30).
- Le tableau est défini par un **bloc jour**, de la ligne de `{{jour}}` à celle de `{{total_jour}}`, recopié pour chaque jour travaillé. Dans ce bloc, la ligne de `{{tag}}` et `{{duree}}` est recopiée pour chaque tag du jour. La mise en forme suit.
- **Point à vérifier en premier** : qu'openpyxl conserve bien le logo (image) du modèle à l'ouverture et à l'enregistrement. Si ce n'est pas fiable, propose une alternative avant d'aller plus loin.

### 6.4 Personnaliser la time sheet

Un écran ouvert depuis Time sheets et depuis Réglages, avec les réglages à gauche et un aperçu à droite, sur des données d'exemple, mis à jour à chaque changement. Un seul modèle, commun à tous les clients.

- **Identité** : logo (PNG ou JPEG, en haut à droite), coordonnées, couleur d'accent (filet du titre et ligne du total facturé), police.
- **Textes** : titre, libellés du temps réel et du temps facturé, mention de bas de page, zone de signature.
- **Contenu** : détail des actions sous chaque tag (désactivé au départ, car le client voit alors les libellés), total par jour, récapitulatif par tag, total réel, total facturé.
- **Format** : dates courtes ou en toutes lettres, durées en heures et minutes ou en heures décimales. L'arrondi ne change pas.
- Rien n'est écrit avant « Enregistrer ». L'appli écrit alors `modele-timesheet.xlsx`, puis `timesheet.json`, qui garde les choix et l'empreinte du modèle.
- Si le modèle présent ne vient pas de cet écran, ou a été modifié dans Excel, l'appli demande l'accord de l'utilisateur et garde une copie datée (`modele-timesheet-AAAA-MM-JJ.xlsx`) avant de le remplacer.
- Les time sheets déjà générées ne changent pas.

## 7. Interface

### 7.1 Technique

- **pywebview** : fenêtres macOS natives affichant du HTML/CSS/JS local, avec une API Python exposée au JavaScript. PySide6 est une alternative acceptable si tu as une raison solide, à me soumettre dans le plan.
- Aucune ressource chargée depuis Internet à l'exécution : les polices Archivo et Figtree sont embarquées dans le paquet (licence OFL).

### 7.2 Charte

La charte complète est dans `docs/charte/dev-ucielab-design.md` (si le skill **dev-ucielab-design** est installé dans ta session, c'est la même chose). Voici l'essentiel :

- Le socle graphique (couleurs, polices, icônes, boutons, champs, fenêtres, messages) vient du kit commun U-CIE Labs, copié dans `opentkeeper/ui/ucielab/`. Cette copie ne se modifie pas : on change le kit, puis on le recopie. `ui/style.css` ne contient que ce qui est propre à OpenTKeeper.
- Coque : barre latérale à gauche (260 px, fond `sidebar`, bordure droite), volet principal sur `surface`, en-tête avec titre Archivo 800 21 px et sous-titre 13,5 px `muted`.
- Nom de produit « OpenTKeeper » en Archivo 800 suivi d'un point rouge (une forme, pas un caractère). Icône d'appli : carré arrondi couleur `text` avec un T blanc et un petit point rouge en bas à droite.
- Thèmes **UCIE clair** (par défaut), **UCIE graphite** (sombre) et **UCIE papier** (lecture), plus un mode automatique qui suit macOS (clair ou graphite).
- Taille du texte réglable : normale, grande, très grande.
- Un message d'erreur reste affiché jusqu'à ce qu'on le ferme ; les autres disparaissent seuls.
- Le rouge est un accent : points, icône active, chrono en marche, focus. Les boutons principaux sont noirs en thème clair (fond `text`, texte `surface`), jamais rouges.
- Icônes SVG au trait (style Lucide, 16 à 18 px, épaisseur 1,8). Jamais d'emoji.
- Pas de tiret cadratin dans les textes. Typographie française : espace insécable avant `: ; ? !`, guillemets « ».

| Jeton | UCIE clair | UCIE graphite |
| --- | --- | --- |
| bg | #faf8f5 | #161514 |
| surface | #ffffff | #1e1d1b |
| surface2 | #f2eee8 | #2b2926 |
| sidebar | #f7f4ef | #1a1918 |
| field | #ffffff | #161514 |
| text | #18181b | #f3f1ed |
| muted | #6b665f | #a39e97 |
| border | #e6e0d7 | #33302c |
| brand | #e2001a | #ef5350 |
| ok / okBg | #1d7a4f / #e5f4ec | #6fd3a1 / #1d3329 |
| warn / warnBg | #94600f / #fbf0dc | #e7b765 / #3a2f1b |
| danger / errBg | #b42318 / #fdecea | #ff7b72 / #3a1f1d |

### 7.3 Langues

Interface bilingue **français et anglais** dès la V1, choix dans les Réglages et dans la barre latérale. Toutes les chaînes passent par un fichier de traduction, aucune chaîne en dur dans le HTML ou le JS. Le français est la langue de référence.

### 7.4 Écrans (voir `docs/maquettes/`)

1. **Chrono** : choix du dossier (actifs uniquement), champ action avec suggestions des libellés déjà utilisés sur ce dossier, chrono en grand, Start / Pause / Stop, tâches en parallèle, compteurs aujourd'hui / mois / cumul du dossier (en heures, avec l'équivalent en jours entre parenthèses), liste des tranches du jour.
2. **Chrono resté ouvert** : voir 4.1.
3. **Dossiers** : actifs groupés par client avec leur cumul, onglet « Clôturés », création, clôture avec confirmation détaillée.
4. **Journal** : tranches filtrables par dossier et par période, lignes illisibles signalées, panneau de correction et d'ajout.
5. **Time sheets** : dossier, période, rangement des actions sous des tags, aperçu des totaux, chemin du fichier produit, bouton Générer. Un bouton ouvre « Personnaliser la time sheet » (6.4).
6. **Réglages** : dossier racine, langue, thème, taille du texte, durée d'une journée en heures (8 par défaut, propre à chaque Mac), liste des tags, personnalisation et ouverture du modèle Excel, vérification des mises à jour.
7. **Mode mini** : petite fenêtre (360 px de large environ) que l'on garde ouverte en permanence, avec option « toujours au premier plan ». Contenu : dossier, action, Start/Pause et Stop, temps depuis Start, total du jour, total du mois, tâche en parallèle et bouton pour en lancer une. Un bouton ouvre la fenêtre complète. L'appli mémorise le dernier mode utilisé.
8. **À propos** : fenêtre ouverte au-dessus de l'écran en cours, depuis le logo ou le menu, fermée par la croix, Échap ou un clic à côté. Gabarit commun des applis U-CIE Labs (icône, « U-CIE LABS », nom avec point rouge, pastilles version, « Licence MIT », « Vos données restent dans votre dossier », © 2026 Philippe Buschini · www.buschini.com, lien vers le code source, crédits et licences, « fourni « tel quel », sans garantie »).
9. **Activité** (entre Journal et Time sheets dans le menu) : la charge de travail d'une année, voir 7.5.

Accessibilité : vrais `<button>`, `<label>` et `<input>`, `aria-label` sur les boutons à icône seule, focus visible, `prefers-reduced-motion` respecté (le point rouge du chrono ne clignote plus).

### 7.5 Activité

- Une carte de l'année : une case par jour, une colonne par semaine, du lundi au dimanche. Total de l'année, jours travaillés, moyenne par jour travaillé, nombre de journées de 8 h et plus.
- Teintes à seuils fixes, les mêmes pour tous les clients et toutes les années : moins de 2 h, 2 à 4 h, 4 à 6 h, 6 à 8 h, 8 h et plus (point rouge). Par semaine : 5, 10, 20 et 30 h.
- Sous la carte, une ligne par client ou par dossier, avec une case par semaine. Un clic sur un client montre sa carte et ses dossiers, un clic sur un dossier montre sa carte et ses actions. Les dossiers clôturés sont compris.
- Un clic sur un jour montre ses actions et leur durée, avec un bouton vers le Journal.
- Mêmes règles que les compteurs du Chrono (section 4) : les chevauchements comptent en entier, une tranche ouverte compte jusqu'à maintenant, les lignes illisibles sont ignorées.

## 8. Paquet et mises à jour

L'appli sera publiée sur GitHub en dépôt public, sous licence MIT.

### 8.1 Paquet

- Projet décrit par `pyproject.toml`, paquet `opentkeeper`, point d'entrée `opentkeeper` qui lance l'interface.
- Installation documentée : `pipx install git+https://github.com/<compte>/opentkeeper`.
- Le numéro de version est défini à **un seul endroit** (`opentkeeper/__init__.py` ou `pyproject.toml`) et affiché dans l'écran À propos.
- Chaque version publiée correspond à un tag Git `vX.Y.Z` et à une **GitHub Release** avec ses notes.
- Propose dans le plan si une appli `.app` (py2app) jointe aux Releases vaut la peine en plus de pipx, sans la faire en V1 sauf accord.

### 8.2 Vérification des mises à jour

- Au lancement, puis au plus une fois par 24 h, l'appli interroge l'API publique GitHub : `GET https://api.github.com/repos/<compte>/opentkeeper/releases/latest`. Pas de jeton, pas de compte.
- Elle compare le `tag_name` à sa version (comparaison sémantique, avec `packaging.version`). Les pré-versions sont ignorées.
- Si une version plus récente existe, un **bandeau rouge**, bien visible, s'affiche en haut du volet principal (et une pastille dans le mode mini) : « Version X.Y.Z disponible », avec deux actions : « Voir les nouveautés » (ouvre la page de la Release dans le navigateur) et « Plus tard » (masque le bandeau pour cette version). La commande de mise à jour, `pipx upgrade opentkeeper`, est rappelée avec un bouton pour la copier.
- **Rien ne s'installe automatiquement.**
- Sans réseau, en cas d'erreur ou de limite de l'API, l'appli ne dit rien et réessaie au prochain lancement. La vérification ne doit jamais ralentir le démarrage (fil d'exécution à part, délai court).
- Réglages : un interrupteur « Vérifier les mises à jour » (activé par défaut), la date de la dernière vérification et un bouton « Vérifier maintenant ». Une phrase indique ce qui est envoyé : uniquement une requête anonyme à GitHub, aucune donnée du journal.

## 9. Qualité

- Tests **pytest** sur tout le module `core` : lecture et écriture du journal, lignes illisibles, coupure à minuit (y compris le 31 décembre), chevauchements, totaux, arrondi, attribution des tags, détection des tranches ouvertes, génération Excel (contenu des cellules), comparaison de versions.
- GitHub Actions : tests sur macOS à chaque push.
- README bilingue EN/FR en suivant `docs/charte/dev-ucielab-readme.md` (ou le skill **dev-ucielab-readme**) : à quoi sert l'appli, installation pipx, premier lancement, format du journal, modèle Excel, mise à jour.
- Code commenté en anglais, interface en français et en anglais.

## 10. Jalons

La méthode de travail associée à ces jalons est décrite dans `CLAUDE.md`.

1. **Socle** : structure du projet, `pyproject.toml`, module `core` (journal, dossiers, tags, calculs) et ses tests. Aucune interface.
2. **Time sheet** : vérification d'openpyxl et du logo, modèle par défaut, génération Excel et tests.
3. **Fenêtre principale** : pywebview, coque, thèmes, i18n, écran Chrono complet avec parallèle.
4. **Chrono resté ouvert, Journal, saisie manuelle.**
5. **Dossiers et clôture, écran Time sheets.**
6. **Mode mini, Réglages, À propos.**
7. **Paquet, vérification des mises à jour, GitHub Actions, README.**

## 11. Version téléphone

Une page web, dans `mobile/`, que l'on ajoute à l'écran d'accueil de l'iPhone. Elle sert à lancer et à arrêter un chrono en déplacement. Tout le reste (corrections, time sheets, clôture, création de dossiers) se fait sur le Mac.

### 11.1 Accès aux données

- HTML, CSS et JavaScript écrits à la main, sans aucun code extérieur. Page publiée par GitHub Pages à l'adresse `opentkeeper-mobile.buschini.com`, réservée à cette page : une autre page servie à la même adresse pourrait lire l'autorisation Dropbox.
- Le téléphone parle directement à Dropbox, sans serveur. L'app Dropbox est limitée à son propre dossier, et sa clé secrète n'est jamais dans le dépôt.
- La page lit `dossiers.json` et n'écrit que dans `journal-AAAA.csv`. Elle lit l'année en cours et la précédente.
- **Écriture sûre** : chaque écriture porte sur la version exacte qui vient d'être lue. Si le fichier a changé entre-temps, Dropbox la refuse, la page relit tout, vérifie de nouveau et recommence, cinq fois au plus.
- Un Mac hors ligne qui écrit en même temps que le téléphone peut créer une copie en conflit, que l'appli Mac signale déjà.

### 11.2 Comportement

- **Start** : un dossier actif et une action. Refusé si une tranche est déjà ouverte, où que ce soit : les actions en parallèle se lancent sur le Mac.
- **Stop** : ferme n'importe quelle tranche ouverte, y compris lancée sur un Mac. S'il y en a plusieurs, chacune a son bouton.
- **Pas de Pause** : on arrête, puis on relance la tranche depuis la liste du jour.
- **Chrono oublié** : si la tranche ouverte date d'un autre jour, la page propose d'indiquer l'heure de fin réelle, jamais dans le futur, ou de laisser tourner.
- **Au changement d'année**, la fin est écrite dans le nouveau journal avant de fermer la ligne de l'ancien : une coupure de réseau laisse un doublon visible plutôt qu'une perte de temps.
- **Sans réseau** : la page s'ouvre quand même et montre la dernière lecture, gardée dans le téléphone jusqu'à la déconnexion. Le chrono affiché continue, mais on ne peut ni lancer ni arrêter.
- **Relecture** : à l'ouverture, après chaque geste, puis toutes les 30 secondes tant que la page est visible.
- **Totaux du jour et du mois** : même calcul que sur le Mac. Ils sont masqués tant qu'un chrono oublié n'est pas réglé.
- **Frise du jour** : les heures travaillées, de 8 h à 20 h, élargie si une tranche commence plus tôt ou finit plus tard. Le chrono en cours y est en rouge.
- **Chrono en cours** : un panneau sombre dans les deux thèmes, à l'image de l'icône. Start et Stop occupent la même place.
- Langue et thème : ceux du téléphone.

### 11.3 Règles en double

Le téléphone n'exécute pas Python. `mobile/journal.js` reprend donc les seules règles utiles à Start et Stop : lecture du journal, coupure à minuit, écriture d'une ligne, totaux du jour et du mois, libellés. `tests/test_mobile.py` donne les mêmes fichiers aux deux versions et compare les résultats. Toute modification d'une de ces règles dans `core` se fait aussi dans `mobile/journal.js`.
