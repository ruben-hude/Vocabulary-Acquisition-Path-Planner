"""Tests for Dijkstra path finding."""

import pytest

from vocabulary_acquisition_path_planner.models.learner_vocabulary import (
    LearnerVocabulary,
)
from vocabulary_acquisition_path_planner.models.media import Media
from vocabulary_acquisition_path_planner.search.graph import Graph
from vocabulary_acquisition_path_planner.search.path_finder import PathFinder


def test_path_finder_returns_the_lowest_cost_path():
    first = Media({"play": 1})
    expensive = Media({"play": 1, "read": 10})
    target = Media({"play": 1})
    graph = Graph([first, expensive, target])

    result = PathFinder(graph).find_path(target)

    assert result.media == (target,)
    assert result.cost == 1


def test_path_finder_can_reach_target_after_an_intermediate_media():
    first = Media({"play": 1})
    target = Media({"play": 1, "read": 1})
    graph = Graph([first, target])

    result = PathFinder(graph).find_path(target)

    assert result.media == (target,)
    assert result.cost == 2


def test_path_finder_respects_time_limit():
    graph = Graph([Media({"play": 1})])
    finder = PathFinder(graph)

    with pytest.raises(TimeoutError, match="time limit"):
        finder.find_path(graph.media[0], time_limit_seconds=0)


def test_path_finder_uses_k_pairwise_paths_to_reduce_search_graph():
    first = Media({"known": 10, "play": 10})
    second = Media({"known": 10, "read": 10})
    target = Media({"play": 10, "read": 10})
    initial_vocabulary = LearnerVocabulary(exposure_threshold=1)
    initial_vocabulary.account_for_media(Media({"known": 10}))
    graph = Graph(
        [first, second, target],
        initial_vocabulary=initial_vocabulary,
        comprehension_threshold=0.5,
    )
    finder = PathFinder(graph)

    assert finder._candidate_media(target, 1, None) == (first, target)

    result = finder.find_path(target, k=1)
    assert result.media == (first, target)


@pytest.mark.parametrize("k", [0, -1, 1.5])
def test_path_finder_requires_positive_integer_k(k):
    graph = Graph([Media({"play": 1})])

    with pytest.raises(ValueError, match="k must be a positive integer"):
        PathFinder(graph).find_path(graph.media[0], k=k)
