# Interactive Book Map

## Description

This interactive map visualizes vocabulary relationships between the books
available in `data/raw/gutenberg_books`.

Each downloaded book is represented by a node labeled with its title from
`data/books_metadata.json`. The legacy `/api/similarities` endpoint supplies
the current map's pair scores using directional word-group occurrence
coverage. It is separate from the top-five Jaccard graph described below.

```text
similarity(source, target) =
  target occurrences in families found in source / target's total occurrences
```

The **Similarity threshold** slider shows only connections whose similarity is
greater than or equal to the selected value. The value ranges from 0% to 100%.
Clicking a book shows only its connections. Click the empty map background to
show all connections again.
The books are positioned using a D3.js force simulation and can be moved with
the mouse.

## Requirements

- Python 3
- Project dependencies
- FastAPI and Uvicorn
- An internet connection to load D3.js from its CDN

From the project root, optionally create and activate a virtual environment,
then install the required dependencies:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install "fastapi[standard]"
pip install pandas openpyxl
```

On macOS or Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install "fastapi[standard]"
pip install pandas openpyxl
```

## Launch

From the project root, start the FastAPI server.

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

Keep the terminal open while using the application.

Open the page you want to test:

```text
http://127.0.0.1:8000/render.html
```

The server exposes the interactive page and API routes through
`src/app/main.py`. The static page is located in `src/app/routes/static`.

## Test the profile workflow

The `index.html` page uses the real profile and path APIs. Start the server
using the command for your operating system above. The root URL (`/`) redirects
to this page; you can also open it directly:

```text
http://127.0.0.1:8000/index.html
```

On the profile page, select the known-words count to open **Mes livres lus**.
The page lists completed books from newest to oldest and provides a search by
title or author. Select a result to mark it as read or undo its read status.
Those changes are stored in `data/processed/reading_history.json`.
Select **Modifier le profil** to update the displayed name; it is saved in
`data/processed/profile.json`, and the profile icon uses the name's initial.

To calculate a directional path from the learner profile, open
`http://127.0.0.1:8000/coverage-graph.html`, select a target book from the graph
or search, then choose **Chercher un chemin vers ce livre**. The page displays
up to five paths at a 90% minimum-coverage floor and excludes books already
marked as read.

## Top-five Jaccard document graph API

The document graph uses distinct word-family IDs and Jaccard similarity. Each
book selects up to five other books with the highest positive similarity; an
edge is kept if either book selects the other. There is no minimum similarity
floor. The standalone Jaccard graph page is not included in this branch; the
API and its local artifact remain available:

```powershell
$env:PYTHONPATH = "$PWD\src"
python scripts\build_document_graph.py
```

- `GET /api/document-graph` returns the symmetric top-five edges and their
  Jaccard scores.
- `GET /api/document-path/{target_id}` runs breadth-first search from the
  learner's known word families. A document is an initial neighbor when at
  least 80% of its distinct families are known. Already-read books are omitted
  from the returned path.
- `GET /api/document-path/{source_id}/{target_id}` finds the shortest path
  between two documents. The source document is not repeated in the returned
  list.

The profile page links to `coverage-graph.html`, which visualizes the
directional coverage graph. `GET /api/coverage-graph` returns up to five
highest-coverage outgoing edges per book; the displayed arrow `A → B` means
that the score measures how much of B's vocabulary is covered by A. The
reciprocal edge, if present, has its own score and direction.

The profile vocabulary is derived from read books using the
`LearnerVocabulary` exposure threshold. The existing `/api/path/{target_id}`
and `/api/similarities` endpoints remain unchanged.

The Jaccard score between two documents is the size of their family
intersection divided by the size of their family union. The profile-to-book
coverage threshold remains 80%; it is separate from document-to-document
neighbor selection.

## Directional coverage paths

The directional graph page selects a target and calculates paths from the
learner's known vocabulary using
`GET /api/coverage-path/{target_id}?k=5&min_coverage=0.9`. Profile-to-book
coverage provides the possible first steps, and the search then follows the
precomputed directed book graph. Each result includes its initial
`profile_coverage`, book-to-book `coverages`, and overall minimum coverage.
All transitions, including the initial profile transition, must meet the
`min_coverage` floor (0–1; default 0.9). Paths are ordered by the total
`word_count` of books to read and include that total and the number of
transitions. The virtual profile-to-first-book edge counts as one transition.
Books already marked as read are excluded from the start set and routes. The
page highlights the selected path, including any transition not among the
five outgoing edges shown for general graph exploration.

The corpus media is loaded once per server process, and profile start scores
are cached by the set of read books. Updating reading history produces a new
profile score vector on its next path request. Rebuild the pairwise matrix with
`scripts/booksimilaritytoJSON.py`, then build the corpus-specific graph with
`scripts/build_coverage_graph.py`; restart the server after corpus or
word-family registry changes.

The source-to-target endpoint
`GET /api/coverage-path/{source_id}/{target_id}?k=5&min_coverage=0.9` remains
available for API clients; there is no separate Parcours page. Selecting a
profile-to-target path on the directional graph saves it through
`PUT /api/current-path`, and the profile loads it through `GET /api/current-path`.
The selection is stored in `data/processed/current_path.json`. The graph
artifact is `data/processed/coverage_graph.json`. Zero-coverage pairs are not
graph edges.

The legacy `GET /api/path/{target_id}` endpoint remains available for clients
that need a learner-history-based search.

## Structure

- `main.py`: main FastAPI application.
- `routes/pathhandler.py`: book and similarity API routes.
- `routes/profilehandler.py`: profile and preferences API routes.
- `static/render.html`: HTML interface for the map.
- `static/render.js`: Data retrieval, D3.js graph construction, and similarity
  threshold handling.
