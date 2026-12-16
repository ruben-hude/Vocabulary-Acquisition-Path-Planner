"""K shortest paths over a precomputed directional coverage graph."""

from dataclasses import dataclass
import heapq
import itertools
from math import isfinite
from typing import Mapping


DEFAULT_MIN_COVERAGE = 0.95


@dataclass(frozen=True)
class CoveragePath:
    """A path and its directional coverage at each transition."""

    book_ids: tuple[str, ...]
    coverages: tuple[float, ...]
    word_count: int = 0

    @property
    def minimum_coverage(self) -> float:
        return min(self.coverages, default=1.0)


class CoverageGraph:
    """Search a directed graph whose edges are precomputed word coverage."""

    def __init__(self, scores: Mapping[str, Mapping[str, float]]):
        if not isinstance(scores, Mapping) or not scores:
            raise ValueError("scores must be a non-empty mapping")

        self.scores = {}
        book_ids = set(scores)
        for source_id, row in scores.items():
            if not isinstance(source_id, str) or not source_id:
                raise ValueError("book IDs must be non-empty strings")
            if not isinstance(row, Mapping):
                raise ValueError("each score row must be a mapping")

            normalized_row = {}
            for target_id, score in row.items():
                if (
                    not isinstance(target_id, str)
                    or not target_id
                    or target_id not in book_ids
                    or target_id == source_id
                    or not isinstance(score, (int, float))
                    or isinstance(score, bool)
                    or not isfinite(score)
                    or not 0 <= score <= 1
                ):
                    raise ValueError("scores contain an invalid edge")
                if score > 0:
                    normalized_row[target_id] = float(score)
            self.scores[source_id] = normalized_row

    def shortest_paths(
        self,
        source_id: str,
        target_id: str,
        *,
        k: int = 5,
        min_coverage: float = DEFAULT_MIN_COVERAGE,
        word_counts: Mapping[str, int] | None = None,
    ) -> tuple[CoveragePath, ...]:
        """Return up to ``k`` loopless paths, ordered by total word count."""
        if source_id not in self.scores or target_id not in self.scores:
            raise ValueError("source and target must be in the graph")
        self._validate_search_options(k, min_coverage)
        normalized_word_counts = self._normalize_word_counts(word_counts)
        if source_id == target_id:
            return (CoveragePath((source_id,), (), 0),)

        paths = self._k_shortest_paths(
            source_id,
            target_id,
            k,
            min_coverage,
            normalized_word_counts,
            {},
            set(),
        )
        return tuple(
            CoveragePath(
                book_ids=path,
                coverages=tuple(
                    self.scores[source][target]
                    for source, target in zip(path, path[1:])
                ),
                word_count=sum(
                    normalized_word_counts[book_id]
                    for book_id in path[1:]
                ),
            )
            for path in paths
        )

    def shortest_paths_from_profile(
        self,
        start_scores: Mapping[str, float],
        target_id: str,
        *,
        k: int = 5,
        min_coverage: float = DEFAULT_MIN_COVERAGE,
        excluded_book_ids: tuple[str, ...] = (),
        word_counts: Mapping[str, int] | None = None,
    ) -> tuple[CoveragePath, ...]:
        """Return lowest-word-count paths from a virtual profile source."""
        if target_id not in self.scores:
            raise ValueError("target must be in the graph")
        self._validate_search_options(k, min_coverage)
        normalized_word_counts = self._normalize_word_counts(word_counts)
        if not isinstance(start_scores, Mapping):
            raise ValueError("start_scores must be a mapping")
        if isinstance(excluded_book_ids, str):
            raise ValueError("excluded_book_ids must be an iterable of IDs")

        excluded = set(excluded_book_ids)
        if any(book_id not in self.scores for book_id in excluded):
            raise ValueError("excluded book IDs must be in the graph")
        if target_id in excluded:
            return ()

        profile_row = {}
        for book_id, score in start_scores.items():
            if (
                book_id not in self.scores
                or not isinstance(score, (int, float))
                or isinstance(score, bool)
                or not isfinite(score)
                or not 0 <= score <= 1
            ):
                raise ValueError("start_scores contain an invalid entry")
            if score > 0 and book_id not in excluded:
                profile_row[book_id] = float(score)

        profile_source_id = "__learner_profile__"
        while profile_source_id in self.scores:
            profile_source_id += "_"

        paths = self._k_shortest_paths(
            profile_source_id,
            target_id,
            k,
            min_coverage,
            normalized_word_counts,
            {profile_source_id: profile_row},
            excluded,
        )
        return tuple(
            CoveragePath(
                book_ids=path[1:],
                coverages=tuple(
                    self.scores[source][target]
                    for source, target in zip(path[1:], path[2:])
                ),
                word_count=sum(
                    normalized_word_counts[book_id]
                    for book_id in path[1:]
                ),
            )
            for path in paths
        )

    def _normalize_word_counts(
        self,
        word_counts: Mapping[str, int] | None,
    ) -> dict[str, int]:
        if word_counts is None:
            return dict.fromkeys(self.scores, 1)
        if not isinstance(word_counts, Mapping) or set(word_counts) != set(
            self.scores
        ):
            raise ValueError("word_counts must contain every graph book")
        if any(
            not isinstance(word_count, int)
            or isinstance(word_count, bool)
            or word_count < 0
            for word_count in word_counts.values()
        ):
            raise ValueError("word_counts must be non-negative integers")
        return dict(word_counts)

    @staticmethod
    def _validate_search_options(k: int, min_coverage: float) -> None:
        if not isinstance(k, int) or isinstance(k, bool) or k < 1:
            raise ValueError("k must be a positive integer")
        if (
            not isinstance(min_coverage, (int, float))
            or isinstance(min_coverage, bool)
            or not isfinite(min_coverage)
            or not 0 <= min_coverage <= 1
        ):
            raise ValueError("min_coverage must be between 0 and 1")

    def _k_shortest_paths(
        self,
        source_id: str,
        target_id: str,
        k: int,
        min_coverage: float,
        word_counts: Mapping[str, int],
        additional_scores: Mapping[str, Mapping[str, float]],
        excluded_book_ids: set[str],
    ) -> tuple[tuple[str, ...], ...]:
        first_path = self._shortest_path(
            source_id,
            target_id,
            set(),
            set(),
            min_coverage,
            word_counts,
            additional_scores,
            excluded_book_ids,
        )
        if first_path is None:
            return ()

        accepted = [first_path]
        accepted_set = {first_path}
        candidates = []
        candidate_set = set()
        counter = itertools.count()

        while len(accepted) < k:
            previous_path = accepted[-1]
            for spur_index in range(len(previous_path) - 1):
                root = previous_path[: spur_index + 1]
                blocked_nodes = set(root[:-1])
                blocked_edges = {
                    (path[spur_index], path[spur_index + 1])
                    for path in accepted
                    if len(path) > spur_index + 1
                    and path[: spur_index + 1] == root
                }
                spur_path = self._shortest_path(
                    root[-1],
                    target_id,
                    blocked_nodes,
                    blocked_edges,
                    min_coverage,
                    word_counts,
                    additional_scores,
                    excluded_book_ids,
                )
                if spur_path is None:
                    continue

                candidate = root[:-1] + spur_path
                if candidate in accepted_set or candidate in candidate_set:
                    continue
                candidate_set.add(candidate)
                heapq.heappush(
                    candidates,
                    (
                        sum(word_counts[book_id] for book_id in candidate[1:]),
                        candidate,
                        next(counter),
                    ),
                )

            if not candidates:
                break
            _, next_path, _ = heapq.heappop(candidates)
            candidate_set.remove(next_path)
            accepted.append(next_path)
            accepted_set.add(next_path)

        return tuple(accepted)

    def _shortest_path(
        self,
        source_id: str,
        target_id: str,
        blocked_nodes: set[str],
        blocked_edges: set[tuple[str, str]],
        min_coverage: float,
        word_counts: Mapping[str, int],
        additional_scores: Mapping[str, Mapping[str, float]],
        excluded_book_ids: set[str],
    ) -> tuple[str, ...] | None:
        parents: dict[str, str | None] = {source_id: None}
        queue = [(0, 0, source_id)]
        distances = {source_id: 0}
        counter = itertools.count(1)

        while queue:
            cost, _, current_id = heapq.heappop(queue)
            if cost != distances.get(current_id):
                continue
            if current_id == target_id:
                path = [target_id]
                while path[-1] != source_id:
                    path.append(parents[path[-1]])
                path.reverse()
                return tuple(path)
            current_scores = additional_scores.get(
                current_id,
                self.scores.get(current_id, {}),
            )
            for neighbor_id in sorted(current_scores):
                if (
                    neighbor_id in blocked_nodes
                    or neighbor_id in excluded_book_ids
                    or (current_id, neighbor_id) in blocked_edges
                    or current_scores[neighbor_id] < min_coverage
                ):
                    continue
                next_cost = cost + word_counts[neighbor_id]
                if next_cost >= distances.get(neighbor_id, float("inf")):
                    continue
                distances[neighbor_id] = next_cost
                parents[neighbor_id] = current_id
                heapq.heappush(
                    queue,
                    (next_cost, next(counter), neighbor_id),
                )
        return None
