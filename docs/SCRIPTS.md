# Using Scripts in `scripts/`

This guide explains how to execute the Python scripts located in the `scripts/` directory.

## Resolving Import Errors (`src/`)

Because the project modules are located in `src/vocabulary_acquisition_path_planner`, Python will raise a `ModuleNotFoundError` if you run a script directly from the `scripts/` directory without specifying where to find the source files.

To let Python know where to find the dependencies in `src`, use the `PYTHONPATH` environment variable:

```bash
PYTHONPATH=src python3 scripts/find_book_path.py data/raw/gutenberg_books/book_1342.txt data/raw/gutenberg_books/book_11.txt
```

On Windows (PowerShell):
```powershell
$env:PYTHONPATH="src"
python scripts/find_book_path.py data/raw/gutenberg_books/book_1342.txt data/raw/gutenberg_books/book_11.txt
```

On Windows (Command Prompt / CMD):
```cmd
set PYTHONPATH=src
python scripts\find_book_path.py data\raw\gutenberg_books\book_1342.txt data\raw\gutenberg_books\book_11.txt
```

---

## Available Scripts

### 1. `build_document_graph.py`
Builds the symmetric top-five Jaccard graph used by `/api/document-graph` and
`/api/document-path/{target_id}`. Run it again after changing the downloaded
books or the word-family registry.

On Windows (PowerShell):
```powershell
$env:PYTHONPATH="src"
python scripts\build_document_graph.py
```

On macOS and Linux:
```bash
export PYTHONPATH=src
python3 scripts/build_document_graph.py
```

The generated `data/processed/document_graph.json` is local build output and
is not committed. Restart the application after rebuilding the artifact.

### 2. `find_book_path.py`
Finds an optimal reading path between a source book and a target book using available books in the corpus.

* **Positional Arguments:**
  * `source`: Path to the source text file (e.g., `data/raw/gutenberg_books/book_1342.txt`).
  * `target`: Path to the target text file (e.g., `data/raw/gutenberg_books/book_11.txt`).

* **Optional Arguments:**
  * `--comprehension-threshold`: Comprehension threshold required (default: `0.8`).
  * `--time-limit-seconds`: Time limit for the path search in seconds (default: `10`).

* **Usage Example:**
  ```bash
  PYTHONPATH=src python3 scripts/find_book_path.py data/raw/gutenberg_books/book_1342.txt data/raw/gutenberg_books/book_11.txt
  ```

### 3. `booksimilaritytoJSON.py`
Precomputes directional word-group occurrence coverage for every pair of
downloaded books in `data/raw/similarity_books.json`. The source book's
recognized word groups determine what fraction of the target book's
recognized occurrences is covered. The source-target path search uses this
matrix directly, so it does not rebuild pairwise similarities or read the
learner's history for each search.

Run it again after changing the downloaded books or the word-family registry:

```bash
PYTHONPATH=src python3 scripts/booksimilaritytoJSON.py
```

### 4. `build_coverage_graph.py`
Filters the precomputed coverage matrix to books currently in the corpus and
saves a versioned graph artifact in `data/processed/coverage_graph.json`.
Run it after generating or updating `similarity_books.json`, and after changes
to the corpus or word-family registry:

```bash
PYTHONPATH=src python3 scripts/build_coverage_graph.py
```

The application verifies the artifact against the current corpus and registry
before using it. Rebuild the graph after modifying either source.

### 5. `find_non_obvious_book_path.py`
Scans available books in `data/raw/gutenberg_books/` to find a source and target pair where direct reading is insufficient, but a valid multi-step learning path exists.

* **This script takes no command-line arguments.** Configuration variables (directory, threshold, time limit) are defined at the top of the file.

* **Usage Example:**
  ```bash
  PYTHONPATH=src python3 scripts/find_non_obvious_book_path.py
  ```

---

### 4. `enrich_book_details.py`
Adds the Project Gutenberg number (`gutenberg_id`), a back-cover description
(`description`) and a cover link (`cover_url`) to each book in
`data/books_metadata.json`. The Gutenberg number is found with the Gutenberg
catalog (`pg_catalog.csv`), because the Hugging Face IDs do not always match
Gutenberg; the description and cover come from each book's RDF record on
gutenberg.org. Only books without a `gutenberg_id` are processed, so run it
again after `build_library.py` downloads new books. An existing description
(for example from `enrich_descriptions.py`) is kept; it is replaced by the
Gutenberg summary only when it is missing, too short, generic or contains the
Gutenberg license text. An internet connection is required.

The web application uses these fields in the window that opens when a book
title is clicked (`/api/book-info/{id}`).

* **Usage Example:**
  ```bash
  python3 scripts/enrich_book_details.py
  ```
