from itertools import combinations

import pytest

from vocabulary_acquisition_path_planner.search.document_graph import (
    DocumentGraph,
)


def _families(start, end):
    return {f"family-{index}" for index in range(start, end)}


def _exhaustive_top_k_edges(documents, neighbor_limit):
    candidates = {document_id: [] for document_id in documents}
    for first_id, second_id in combinations(sorted(documents), 2):
        first = documents[first_id]
        second = documents[second_id]
        intersection = first & second
        union = first | second
        if intersection and union:
            similarity = len(intersection) / len(union)
            candidates[first_id].append((similarity, second_id))
            candidates[second_id].append((similarity, first_id))

    selected = {}
    for document_id, neighbors in candidates.items():
        for similarity, neighbor_id in sorted(
            neighbors,
            key=lambda item: (-item[0], item[1]),
        )[:neighbor_limit]:
            selected[tuple(sorted((document_id, neighbor_id)))] = similarity
    return tuple(
        (first_id, second_id, similarity)
        for (first_id, second_id), similarity in sorted(selected.items())
    )


def test_indexed_top_k_edges_match_exhaustive_jaccard():
    documents = {
        "a": _families(0, 100),
        "b": _families(0, 90) | _families(100, 110),
        "c": _families(0, 80) | _families(200, 220),
        "d": _families(0, 70) | _families(300, 330),
        "e": _families(300, 330) | _families(400, 470),
        "empty": set(),
    }

    graph = DocumentGraph(documents, neighbor_limit=2)

    assert graph.edges() == _exhaustive_top_k_edges(documents, 2)


def test_top_k_graph_has_no_similarity_floor():
    documents = {
        "a": _families(0, 100),
        "b": _families(0, 50) | _families(100, 150),
    }

    graph = DocumentGraph(documents)

    assert graph.adjacency["a"]["b"] == pytest.approx(1 / 3)


def test_profile_uses_directional_coverage_and_excludes_read_documents():
    document_families = _families(0, 100)
    graph = DocumentGraph(
        {
            "target": document_families,
            "read": document_families,
        }
    )
    known_families = _families(0, 80) | _families(1000, 1905)

    assert graph.profile_similarity_scores(known_families)["target"] == 0.8
    assert graph.profile_neighbors(
        known_families,
        excluded_document_ids={"read"},
    ) == ("target",)


def test_breadth_first_search_returns_shortest_path_from_multiple_starts():
    graph = DocumentGraph(
        {
            document_id: {document_id}
            for document_id in ("a", "b", "c", "d")
        },
        adjacency={
            "a": {"b": 0.5},
            "b": {"a": 0.5, "c": 0.5},
            "c": {"b": 0.5, "d": 0.5},
            "d": {"c": 0.5},
        },
    )

    assert graph.shortest_path(["a"], "d") == ("a", "b", "c", "d")
    assert graph.shortest_path(["a"], "d", {"b"}) is None
    assert graph.shortest_path(["a", "c"], "d") == ("c", "d")


def test_empty_documents_have_no_edges_and_cannot_match_profile():
    graph = DocumentGraph({"empty": set(), "other": {"family"}})

    assert graph.adjacency == {"empty": {}, "other": {}}
    assert graph.profile_neighbors({"family"}) == ("other",)


def test_document_graph_round_trips_without_rebuilding_edges():
    graph = DocumentGraph({"a": {"one", "two"}, "b": {"one", "two"}})

    assert DocumentGraph.from_dict(graph.to_dict()).to_dict() == graph.to_dict()


@pytest.mark.parametrize("neighbor_limit", [0, -1, 1.5, True])
def test_document_graph_rejects_invalid_neighbor_limits(neighbor_limit):
    with pytest.raises(ValueError, match="neighbor_limit"):
        DocumentGraph({"a": {"family"}}, neighbor_limit=neighbor_limit)
