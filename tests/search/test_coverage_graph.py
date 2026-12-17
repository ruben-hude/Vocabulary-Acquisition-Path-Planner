import pytest

from vocabulary_acquisition_path_planner.search.coverage_graph import (
    CoverageGraph,
    DEFAULT_MIN_COVERAGE,
)


def test_coverage_graph_returns_k_shortest_paths_and_bottlenecks():
    graph = CoverageGraph({
        "a": {"b": 0.8, "c": 0.7, "d": 0.9},
        "b": {"d": 0.6},
        "c": {"d": 0.75},
        "d": {},
    })

    paths = graph.shortest_paths("a", "d", k=3, min_coverage=0.0)

    assert [path.book_ids for path in paths] == [
        ("a", "d"),
        ("a", "b", "d"),
        ("a", "c", "d"),
    ]
    assert [path.minimum_coverage for path in paths] == [
        0.9,
        0.6,
        0.7,
    ]


def test_shortest_paths_from_profile_searches_all_starts_and_excludes_read_books():
    graph = CoverageGraph({
        "a": {"target": 0.95},
        "b": {"target": 0.94},
        "target": {"a": 0.91, "b": 0.92},
    })

    paths = graph.shortest_paths_from_profile(
        {"a": 0.99, "b": 0.95, "target": 0.9},
        "target",
        k=2,
        min_coverage=0.9,
        excluded_book_ids=("a",),
    )

    assert [path.book_ids for path in paths] == [
        ("target",),
        ("b", "target"),
    ]
    assert [path.coverages for path in paths] == [(), (0.94,)]


def test_profile_paths_are_ordered_by_total_word_count_and_report_transitions():
    graph = CoverageGraph({
        "a": {"target": 0.95},
        "b": {"c": 0.95},
        "c": {"target": 0.95},
        "target": {},
    })

    paths = graph.shortest_paths_from_profile(
        {"a": 0.99, "b": 0.99},
        "target",
        k=2,
        min_coverage=0.9,
        word_counts={"a": 1000, "b": 10, "c": 15, "target": 500},
    )

    assert [path.book_ids for path in paths] == [
        ("b", "c", "target"),
        ("a", "target"),
    ]
    assert [path.word_count for path in paths] == [525, 1500]
    assert [len(path.book_ids) for path in paths] == [3, 2]


def test_coverage_graph_uses_directional_edges_and_skips_zero_coverage():
    graph = CoverageGraph({
        "a": {"b": 0.8, "c": 0},
        "b": {},
        "c": {"a": 0.9},
    })

    assert graph.shortest_paths(
        "a",
        "b",
        min_coverage=0.8,
    )[0].book_ids == ("a", "b")
    assert graph.shortest_paths("b", "a") == ()
    assert graph.shortest_paths("a", "c") == ()


def test_shortest_paths_default_to_the_configured_coverage_threshold():
    graph = CoverageGraph({
        "a": {
            "target": DEFAULT_MIN_COVERAGE - 0.01,
            "b": DEFAULT_MIN_COVERAGE,
        },
        "b": {"target": DEFAULT_MIN_COVERAGE},
        "target": {},
    })

    paths = graph.shortest_paths("a", "target")

    assert [path.book_ids for path in paths] == [("a", "b", "target")]


def test_profile_paths_default_to_the_configured_coverage_threshold():
    graph = CoverageGraph({"a": {"target": 0.99}, "target": {}})

    paths = graph.shortest_paths_from_profile(
        {"a": DEFAULT_MIN_COVERAGE - 0.01},
        "target",
    )

    assert paths == ()


def test_coverage_graph_returns_empty_path_when_source_is_target():
    graph = CoverageGraph({"a": {}})

    path = graph.shortest_paths("a", "a")[0]

    assert path.book_ids == ("a",)
    assert path.minimum_coverage == 1


def test_coverage_graph_filters_paths_below_minimum_coverage():
    graph = CoverageGraph({
        "a": {"b": 0.88, "c": 0.91, "d": 0.85},
        "b": {"e": 0.99},
        "c": {"e": 0.92},
        "d": {"e": 0.99},
        "e": {},
    })

    paths = graph.shortest_paths("a", "e", k=5, min_coverage=0.9)

    assert [path.book_ids for path in paths] == [("a", "c", "e")]
    assert paths[0].minimum_coverage == 0.91


@pytest.mark.parametrize("k", [0, -1, 1.5, True])
def test_coverage_graph_requires_positive_integer_k(k):
    graph = CoverageGraph({"a": {}, "b": {}})

    with pytest.raises(ValueError, match="k must be a positive integer"):
        graph.shortest_paths("a", "b", k=k)


@pytest.mark.parametrize("min_coverage", [-0.1, 1.1, float("nan"), True])
def test_coverage_graph_rejects_invalid_minimum_coverage(min_coverage):
    graph = CoverageGraph({"a": {}, "b": {}})

    with pytest.raises(ValueError, match="min_coverage"):
        graph.shortest_paths("a", "b", min_coverage=min_coverage)


def test_coverage_graph_rejects_invalid_scores():
    with pytest.raises(ValueError, match="invalid edge"):
        CoverageGraph({"a": {"b": 1.1}, "b": {}})


def test_coverage_graph_rejects_incomplete_word_counts():
    graph = CoverageGraph({"a": {"b": 0.95}, "b": {}})

    with pytest.raises(ValueError, match="word_counts"):
        graph.shortest_paths("a", "b", word_counts={"b": 10})
