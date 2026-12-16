# Fonctionnement de l'interface web

L'application permet de suivre le vocabulaire connu, de gérer son historique de
lecture, d'explorer des livres et de chercher un parcours de lecture vers un
livre cible.

## Démarrer l'application

Depuis la racine du dépôt, lancer FastAPI. Sous Windows (PowerShell) :

```powershell
$env:PYTHONPATH = "$PWD\src"
.\.venv\Scripts\python.exe -m fastapi dev src/app/main.py
```

Sous macOS ou Linux :

```bash
export PYTHONPATH=src
.venv/bin/python -m fastapi dev src/app/main.py
```

Ouvrir ensuite <http://127.0.0.1:8000/>. La racine redirige vers la page de
profil. Le serveur doit rester lancé pour que les pages puissent communiquer
avec l'API.

## Navigation

La page de profil regroupe plusieurs vues accessibles par les liens de
l'interface. Les sections Profil, Paramètres, Exploration et Mes livres lus
sont des vues de la même page, sélectionnées par le fragment de l'URL :

| Vue | URL |
| --- | --- |
| Profil | `/index.html#profil` |
| Paramètres | `/index.html#parametres` |
| Exploration | `/index.html#exploration` |
| Mes livres lus | `/index.html#lectures` |
| Graphe directionnel | `/coverage-graph.html` |

Les titres de livres ouvrent une fenêtre de détails contenant, selon les
informations disponibles, la couverture, l'auteur, la date de publication, le
nombre de mots et un résumé. Un lien vers Project Gutenberg est proposé quand
un identifiant correspondant est disponible.

## Profil

Le tableau de bord présente le nom du profil, le niveau estimé, le nombre de
mots connus et son évolution dans le temps. Il montre également les trois
derniers livres lus et l'état du parcours actuellement sélectionné.

Depuis cette vue, l'utilisateur peut ouvrir les paramètres, consulter son
historique, explorer les livres accessibles ou accéder au graphe directionnel.

![Tableau de bord du profil](images/profil.png)

*Capture locale du tableau de bord. Les valeurs visibles sont des données de
présentation et peuvent différer des données du profil.*

## Paramètres

Cette vue permet de modifier le nom affiché sur le profil et le seuil minimal
de couverture utilisé pour les parcours et les transitions du graphe. Le seuil
est réglable de 0 à 100 % ; l'interface conseille de conserver 95 % pour un
usage courant.

Les modifications sont envoyées à l'API et enregistrées dans les préférences
du profil. Après enregistrement du seuil, il est pris en compte lors du
prochain chargement du graphe ou du calcul d'un parcours.

![Paramètres du profil](images/parametres.png)

*La capture montre l'état initial des contrôles avant le chargement des
préférences : le curseur est désactivé tant que ces données ne sont pas
disponibles.*

## Mes livres lus

L'historique liste les livres marqués comme lus, du plus récent au plus ancien.
La zone de recherche accepte un titre ou un nom d'auteur. Après sélection d'un
résultat, le bouton permet de marquer le livre comme lu ou d'annuler ce
marquage.

L'historique intervient aussi dans le calcul des parcours : les livres déjà lus
sont exclus des étapes à proposer. Les changements sont enregistrés dans
`data/processed/reading_history.json`.

![Historique de lecture](images/lectures.png)

*La capture montre la page avant le chargement des données de l'historique ;
la recherche est alors désactivée.*

## Exploration des livres accessibles

La vue Exploration contient une carte interactive de livres sélectionnés selon
leur similarité avec le vocabulaire connu. Le nœud central représente
l'utilisateur ; les anneaux indiquent des niveaux de similarité et les
transitions sont colorées selon leur score. Le bouton **Recalculer 20 livres
proches** renouvelle la sélection.

Sélectionner un livre sur la carte affiche ses informations dans le panneau de
droite. La fiche permet ensuite de le définir comme livre cible. Cette carte
est intégrée dans la page de profil depuis `exploration.html`.

![Exploration des livres accessibles](images/exploration.png)

## Graphe directionnel et parcours

La page **Graphe directionnel** représente les relations de couverture entre
les livres. Une relation est orientée : la couverture d'un livre source vers
un livre cible n'implique pas nécessairement la même couverture dans le sens
inverse.

L'utilisateur peut :

1. rechercher un livre par titre ou identifiant, ou sélectionner un nœud ;
2. consulter ses couvertures entrantes et sortantes ;
3. chercher jusqu'à cinq parcours depuis son vocabulaire vers le livre cible ;
4. examiner les étapes et sélectionner un parcours pour l'afficher sur le
   profil.

La molette permet de zoomer et le glissement du fond de déplacer la vue. Le
bouton **Vue d'ensemble** réinitialise la vue ; le contrôle de disposition
permet de changer l'organisation du graphe.

Le graphe est pré-calculé dans `data/processed/coverage_graph.json`. Si cette
page indique que le graphe est indisponible ou périmé, il faut générer les
similarités sources si nécessaire, puis reconstruire l'artefact :

```powershell
$env:PYTHONPATH = "$PWD\src"
.\.venv\Scripts\python.exe scripts\build_coverage_graph.py
```

Voir [SCRIPTS.md](SCRIPTS.md) pour les prérequis et l'ordre de génération des
données.

![Graphe directionnel](images/graphe-directionnel.png)

*La capture montre l'interface du graphe. L'artefact local n'étant pas généré
au moment de la capture, la page affiche son message d'indisponibilité.*

## Données et disponibilité

Les pages utilisent l'API FastAPI pour charger et mettre à jour le profil,
l'historique, les préférences et le parcours sélectionné. Si l'API n'est pas
accessible, certaines commandes restent désactivées ou les listes restent
vides. La carte Exploration et le Graphe directionnel sont deux visualisations
distinctes ; le second nécessite son propre artefact pré-calculé.

