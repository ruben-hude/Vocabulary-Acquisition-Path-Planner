# Vocabulary Acquisition Path Planner

An experimental project for finding an efficient reading path to help language
learners acquire vocabulary progressively.

## Overview

The project aims to recommend a sequence of media, such as short stories,
articles, or books, whose vocabulary becomes increasingly accessible as the
learner progresses.

The central idea is to model each step as a combination of:

- a piece of media;
- the learner's current vocabulary;
- the vocabulary required to understand the next piece of media.

The planner should then find a path from a learner's starting vocabulary to a
target level/media while taking the cost of each piece of media into account.

## Setting up the environment

### Using Docker (recommended)

Install Docker Desktop, launch it then run the following command from the project root:

```bash
docker compose run --build --rm data-init
docker compose up --build
```

The initialization command downloads and installs the book-data bundle on the
first setup. It requires the archive to be published as a GitHub Release asset;
see the data bundle instructions below.

The first run builds the image and installs the Python dependencies. Docker
reuses the built image on subsequent runs, so the libraries are not installed
again each time. The project data directory is mounted from your computer, so
changes to the data remain available after stopping the container.

Open <http://127.0.0.1:8000/> to use the application. Press `Ctrl+C` to stop it,
or run `docker compose down` in another terminal. If you change the Python
dependencies, rebuild the image with `docker compose up --build`.

### Local Python environment

Install Python 3.13 first, matching the version used by Docker. From the
project root, create a virtual environment and install the dependencies from
the shared requirements file. The commands below invoke the venv's interpreter
directly, so activating it is optional.

### Windows (PowerShell)

```powershell
py -3.13 --version
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe --version
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### macOS and Linux

```bash
python3.13 --version
python3.13 -m venv .venv
.venv/bin/python --version
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt
```

Run the test suite from the project root.

### Windows (PowerShell)

```powershell
.\.venv\Scripts\python.exe -m pytest
```

### macOS and Linux

```bash
.venv/bin/python -m pytest
```

For instructions on running the project scripts, see [docs/SCRIPTS.md](docs/SCRIPTS.md).
For application routes and API workflows, see [docs/APP_ROUTES.md](docs/APP_ROUTES.md).

## Initialize the bundled book data

After the data bundle has been published as a GitHub Release asset, initialize
the corpus once. The command downloads the configured archive, checks its
SHA-256, installs the books and matching JSON files, and refreshes the
precomputed graph's source fingerprint. It does not replace the profile,
reading history, or preferences.

### Windows (PowerShell, using the venv)

```powershell
.\.venv\Scripts\python.exe scripts\initialize_data_bundle.py --replace-corpus
```

### macOS and Linux (using the venv)

```bash
.venv/bin/python scripts/initialize_data_bundle.py --replace-corpus
```

### Docker

```bash
docker compose run --rm data-init
```

The bundle configuration is in `data/bootstrap/manifest.json`. To rebuild the
release archive from the local corpus, run
`.\.venv\Scripts\python.exe scripts\package_data_bundle.py` on Windows or
`.venv/bin/python scripts/package_data_bundle.py` on macOS and Linux. Upload the
resulting `data/bootstrap/book-library-v1.tar.gz` to a GitHub Release with the
same asset name.

## Download books and complete their metadata

Run these commands from the project root. An internet connection is required.
`build_library.py` downloads English-language book texts from Project Gutenberg
and records their basic metadata. The target size is the active tier in
`data/library_config.json` (1,000, 10,000, or 100,000 books; the default is
1,000 if no valid tier is configured). Passing `--tier` selects and saves the
tier before downloading.

### Windows (PowerShell)

```powershell
.\.venv\Scripts\python.exe scripts\build_library.py --tier 10000
.\.venv\Scripts\python.exe scripts\enrich_book_details.py
```

### macOS and Linux

```bash
.venv/bin/python scripts/build_library.py --tier 10000
.venv/bin/python scripts/enrich_book_details.py
```

The book texts are saved in `data/raw/gutenberg_books/`, and their metadata is
saved in `data/books_metadata.json`. The download step adds fields such as the
title, author, word count, publication year, and Gutenberg release date. It
saves progress as it goes and resumes from books already downloaded.

`enrich_book_details.py` matches each book to the Project Gutenberg catalogue
and adds its Gutenberg ID, description, and cover URL when available. It only
processes books without a Gutenberg ID, so it is safe to rerun after adding
more books. This step makes network requests one book at a time and can take a
long time for large tiers; progress is saved periodically.

If descriptions are still missing, run `enrich_descriptions.py`. It fills
missing descriptions using Open Library or Wikipedia, with a description
generated from the local book text as a fallback. Add `--fast` to skip the
online lookups and use only local text.

### Optional: fill missing descriptions

#### Windows (PowerShell)

```powershell
.\.venv\Scripts\python.exe scripts\enrich_descriptions.py
# Faster local-text fallback; skips Open Library and Wikipedia.
.\.venv\Scripts\python.exe scripts\enrich_descriptions.py --fast
```

#### macOS and Linux

```bash
.venv/bin/python scripts/enrich_descriptions.py
# Faster local-text fallback; skips Open Library and Wikipedia.
.venv/bin/python scripts/enrich_descriptions.py --fast
```

By default, this script targets the active tier. Use `--all` to process every
entry in `books_metadata.json`.

## Run the web application

From the project root, use the instructions for your operating system.

### Windows (PowerShell)

```powershell
$env:PYTHONPATH = "$PWD\src"
.\.venv\Scripts\python.exe scripts\initialize_data_bundle.py --replace-corpus
.\.venv\Scripts\python.exe -m fastapi dev src/app/main.py
```

### macOS and Linux

```bash
export PYTHONPATH=src
.venv/bin/python scripts/initialize_data_bundle.py --replace-corpus
.venv/bin/python -m fastapi dev src/app/main.py
```

On an already initialized checkout, skip the initialization command to keep
your current corpus and local profile data.

Keep the terminal open while using the application, then visit
<http://127.0.0.1:8000/>. Do not open the HTML file directly in the browser;
the page needs the API provided by the server. Press `Ctrl+C` in the terminal
to stop the server.

Lire , lignes 1 à 200
Completed with input: {
  "path": "D:\\Documents\\IMTA\\A2\\PROCOM\\Git\\Vocabulary-Acquisition-Path-Planner\\README.md",
  "view_range": [
    1,
    200
  ]
}

Voici une proposition de texte pour remplacer les sections **Problem Model** et **Path Search** du fichier `README.md`, afin qu'elles reflètent fidèlement l'état actuel et l'architecture réelle du projet :

---

## Problem Model

### Word families & groups

Words are grouped into morphological word families and frequency tiers (sourced from standardized lexical registries, such as comprehensive Excel-based word-family lists) so that inflections and related terms are handled coherently.

### Media (Book) representation

Each piece of media (corpus books) is processed into a `Media` representation containing:
- the unique word groups it contains alongside their occurrence counts;
- its total word count and metadata (title, author, publication date).

### Learner profile & vocabulary coverage

The learner's reading history and acquired vocabulary are tracked dynamically. The application computes coverage percentages against corpus texts based on the set of books the user has marked as read, establishing a baseline profile of known vocabulary to personalize recommendations.

---

## Path Search & Coverage Graph

Instead of exploring an implicit vertex-state space dynamically, the path planner relies on a **precomputed directional coverage graph** (`CoverageGraph`):

- **Nodes:** Each node represents a book from the corpus.
- **Directed Edges:** An edge from book $A$ to book $B$ represents the vocabulary coverage of book $B$ attained after reading book $A$.
- **Coverage Threshold (`min_coverage`):** Transitions are filtered by a configurable minimum coverage threshold (defaulting to 95%, following vocabulary acquisition research such as Paul Nation's work). A book transition is only considered valid if the preceding books provide at least the required percentage of known vocabulary.

### K-Shortest Paths Algorithm

To compute learning paths—either between two specific books or starting from the learner's reading history profile—the application utilizes a **K-shortest path algorithm** (adapted from Yen's algorithm combined with BFS):

1. **Shortest Path Search:** Finds loopless paths that satisfy the minimum coverage constraints at each transition, ordered primarily by the number of hops (books to read).
2. **K-Alternatives:** Generates up to $k$ alternative pathways to give learners flexible options matching their target books or proficiency levels.

## Outlooks
- Improve the algorithm to enable the calculation of the coverage graph for 100,000 texts by using advanced nearest neighbor search such as HNSW, IVF-PQ, RaBitQ, ScaNN, etc. With 1,000 books, the algorithm can reach a threshold of 90% between two books, but not 95%, which is necessary according to P.Nation.
- Change the algorithm to optimize the path by minimizing the number of word to read and not the number of books (which can have a very different number of words)
- Add movies or TV shows suggestions by using the dialogues, must adapt the word exposure to integrate it to the known vocabulary and may be adapt the threshold. Indeed a movie might be easier to understand than a book even if the user does not master 95% of the vocabulary thanks to the context given by the staging.
- In a real use, the user can not download thousands of books, it will be necessary to store data on a distant server. We should also examine how much memory is required to store the graph, depending on the number of available books.
- Adapt the word exposure before adding a word to the known vocabulary and sharpen the the understanding model.
- Add other languages.
- Lead user experiments by letting people use the system for several hours, days or weeks and conclude about the usefulness of the system.
- Add the possibility to the user to prohibit a book suggested by one of the paths computed by the algorithm.
- Add more customization by the user. For instance the user could choose their favorite literary formats like novella, novel, poems collection, biography... They could choose particular styles like love stories, epic adventures or dramas.. It could also be possible to select their most-liked author and so on.


## Interface Functioning
Refer to [Fonctionnement.md](docs/Fonctionnement.md) to discover how the interface works.


