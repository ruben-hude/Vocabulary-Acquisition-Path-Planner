"""Precompute the directional coverage graph for the current book corpus."""

from app.services.precomputed_coverage_graph import (
    BOOKS_PATH,
    GRAPH_PATH,
    build_coverage_graph_file,
)


if __name__ == "__main__":
    graph = build_coverage_graph_file()
    edge_count = sum(len(row) for row in graph.scores.values())
    print(
        f"Built a directional coverage graph for {len(graph.scores)} books "
        f"with {edge_count} positive-coverage edges."
    )
    print(f"Saved to {GRAPH_PATH.relative_to(BOOKS_PATH.parents[2])}")
