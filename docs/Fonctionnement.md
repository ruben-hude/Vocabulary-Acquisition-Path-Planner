# How the Web Interface Works

The app lets you track the vocabulary you know, manage your reading history,
explore books, and find a reading path to a
specific book.

## Browsing

The profile page includes several views accessible via links in
the interface. The Profile, Settings, Explore, and My Read Books sections
are views of the same page, selected by the URL fragment:

| View | URL |
| --- | --- |
| Profile | `/index.html#profil` |
| Settings | `/index.html#paramètres` |
| Explore | `/index.html#exploration` |
| Books I've Read | `/index.html#lectures` |
| Directed Graph | `/coverage-graph.html` |

Book titles open a details window containing, depending on the
available information, the cover, author, publication date,
word count, and a summary. A link to Project Gutenberg is provided when
a corresponding identifier is available.

Translated with DeepL.com (free version)

## Profile

The dashboard displays the profile name, the estimated level, the number of
words known, and how that number has changed over time. It also shows the three
most recently read books and the status of the currently selected reading path.

From this view, the user can open the settings, view their
history, explore available books, or access the directional graph.

![Profile Dashboard](images/profil.png)

*Local screenshot of the dashboard. The values shown are for
display purposes only and may differ from the actual profile data.*

## Settings

This view allows you to change the name displayed on the profile and the minimum
coverage threshold used for paths and transitions in the graph. The threshold
is adjustable from 0 to 100%; the interface recommends keeping it at 95% for
general use.

Changes are sent to the API and saved in the profile’s
preferences. Once the threshold is saved, it is applied the
next time the graph is loaded or a path is calculated.

![Profile Settings](images/parametres.png)

*The screenshot shows the initial state of the controls before the
preferences are loaded: the slider is disabled until this data is
available.*

## Books Read

The history lists books marked as read, from most recent to oldest.
The search field accepts a title or an author's name. After selecting a
result, the button allows you to mark the book as read or to unmark it.

The history is also used to calculate reading paths: books that have already been read
are excluded from the suggested steps. Changes are saved in
`data/processed/reading_history.json`.

![Reading History](images/lectures.png)

*The screenshot shows the page before the history data is loaded;
search is disabled at that point.*

## Exploring Accessible Books

The Exploration view contains an interactive map of books selected based on
their similarity to known vocabulary. The central node represents
the user; the rings indicate levels of similarity, and the
transitions are colored according to their scores. The **Recalculate 20 Similar Books**
button refreshes the selection.

Selecting a book on the map displays its information in the panel on the
right. You can then use the details to set it as the target book. This map
is embedded in the profile page from `exploration.html`.

![Exploring Accessible Books](images/exploration.png)

## Directed Graph and Paths

The **Directed Graph** page displays the cover relationships between
books. A relationship is directed: a cover from a source book to
a target book does not necessarily imply the same cover in the
opposite direction.

The user can:

1. search for a book by title or ID, or select a node;
2. view its incoming and outgoing covers;
3. search for up to five paths from its vocabulary to the target book;
4. examine the steps and select a path to display it on the
   profile.

Use the scroll wheel to zoom and drag the background to pan the view. The
**Overview** button resets the view; the layout control
allows you to change the graph’s organization.

The graph is pre-calculated in `data/processed/coverage_graph.json`. If this
page indicates that the graph is unavailable or out of date, you must generate the
source similarities if necessary, then rebuild the artifact:

```powershell
$env:PYTHONPATH = “$PWD\src”
.\.venv\Scripts\python.exe scripts\build_coverage_graph.py
```

See [SCRIPTS.md](SCRIPTS.md) for prerequisites and the order in which to generate the
data.

![Directed graph](images/graphe-directionnel.png)

*Screenshot of the loaded graph: 1,010 pounds and 4,370 arrows in this environment.*

![Directed graph](images/sélection-livre.png)
*Screenshot of selected book thanks to the search bar, their "Frankenstein or the modern Prometheus" has been selected as the target book*

![Directed graph](images/parcours-proposé.png)
*Screenshot of one among the five paths suggested*

![Directed graph](images/accès-fiche-livre.png)
*Screenshot of the suggestion of the algorithm an intermediary book, the user can access to the cover and a resume by clicking on the book name on the right of the screen*

## Data and Availability

The pages use the FastAPI API to load and update the profile,
history, preferences, and selected route. If the API is not
accessible, certain commands will remain disabled or the lists will remain
empty. The Exploration Map and the Directional Graph are two separate visualizations;
the latter requires its own pre-computed artifact.

