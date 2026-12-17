# Web application routes

## Run the application

From the repository root, start the FastAPI server.

### Windows (PowerShell)

```powershell
$env:PYTHONPATH = "$PWD\src"
fastapi dev src/app/main.py
```

### macOS and Linux

```bash
export PYTHONPATH=src
fastapi dev src/app/main.py
```

Open `http://127.0.0.1:8000/`. The root redirects to the current profile page.

## Profile workflow

The profile page uses the profile and reading-history APIs. Select the
known-words count to open **Mes livres lus**. The page lists completed books
from newest to oldest and lets you search by title or author. Read-state
changes are stored in `data/processed/reading_history.json`.

Select **Paramètres** to update the displayed profile name or the minimum
comprehension threshold. The threshold defaults to 95% and applies to both
directional path searches and displayed graph arrows. Change it only for
testing; leave it at 95% for normal use. Preferences are saved in
`data/processed/user_preferences.json`.

## Directional coverage graph

Open `http://127.0.0.1:8000/coverage-graph.html` to explore directional book
coverage. `GET /api/coverage-graph` returns up to five highest-coverage
eligible outgoing edges per book and up to five eligible incoming edges per
target. Selecting a book shows those best five edges in each direction in its
details and on the graph. The arrow `A -> B` means that the score measures how
much of B's recognized vocabulary is covered by A; the reverse direction has
its own score.

The graph also returns `layout_links`, a separate set of undirected, invisible
similarity links used only to position books. Their score is the geometric mean
of both directional coverage scores. They do not add visible arrows or affect
path search. Use **Disposition par similarité** to switch between this layout
and the previous arrow-based layout.

Select a target book and choose **Chercher un chemin vers ce livre** to find
paths from the learner's known vocabulary. The page requests
`GET /api/coverage-path/{target_id}?k=5`. Profile-to-book
coverage provides the possible first steps, and the search then follows the
precomputed directed book graph. Each result includes its initial
`profile_coverage`, book-to-book `coverages`, and overall minimum coverage.
Every transition, including the initial profile transition, must meet the
configured minimum-coverage floor (default 95%). Paths are ordered by the
total `word_count` of books to read and include that total and the number of
transitions. The virtual profile-to-first-book edge counts as one transition.
Already-read books are excluded. The page can also display transitions in a
selected path that are not among the five edges returned for general graph
exploration.

The source-to-target endpoint
`GET /api/coverage-path/{source_id}/{target_id}?k=5` remains
available to API clients. Choosing a path in the results previews its steps
without changing the saved profile path. Use **Sélectionner ce parcours** to
save it through `PUT /api/current-path`; the profile loads it through
`GET /api/current-path`. Use **Retour** to return to the result list, or select
a step to inspect that book. The selection is stored in
`data/processed/current_path.json`.

The application verifies the precomputed graph against the current corpus and
word-family registry. Rebuild the pairwise matrix with
`scripts/booksimilaritytoJSON.py`, then build the corpus-specific graph with
`scripts/build_coverage_graph.py` after changing either source.

## Structure

- `../src/app/main.py`: FastAPI application and static-file mount.
- `../src/app/routes/pathhandler.py`: book, exploration, and directional coverage routes.
- `../src/app/routes/profilehandler.py`: profile and reading-history routes.
- `../src/app/static/index.html`: profile page.
- `../src/app/static/coverage-graph.html`: directional coverage graph.
