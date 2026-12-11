"""Precompute the document graph using the configured top-k policy."""

from app.services.precomputed_document_graph import (
    BOOKS_PATH,
    GRAPH_PATH,
    build_document_graph_file,
)


if __name__ == "__main__":
    graph = build_document_graph_file()
    print(
        f"Built a top-{graph.neighbor_limit} document graph for "
        f"{len(graph.documents)} books with {len(graph.edges())} edges."
    )
    print(f"Saved to {GRAPH_PATH.relative_to(BOOKS_PATH.parents[2])}")
