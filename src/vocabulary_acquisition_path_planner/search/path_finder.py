"""Shortest-path search over the implicit media graph."""

from dataclasses import dataclass
import heapq
import itertools
import time

from vocabulary_acquisition_path_planner.search.graph import Graph, Vertex


@dataclass(frozen=True)
class PathResult:
    """A path found through the media graph."""

    media: tuple
    cost: int


class PathFinder:
    """Find minimum-cost paths using pairwise pruning and Dijkstra's algorithm."""

    def __init__(self, graph):
        """Create a path finder for an implicit graph."""
        self.graph = graph

    def find_path(self, target_media, time_limit_seconds=None, *, k=10):
        """Return the least-cost path to target media.

        First keep the media appearing in the ``k`` cheapest paths through the
        precomputed pairwise graph, then search that reduced set using the
        learner's cumulative vocabulary state.

        Raise ``ValueError`` when the target is not part of the graph and
        ``LookupError`` when no path exists. Raise ``TimeoutError`` when the
        optional time limit expires before a path is found.
        """
        if target_media not in self.graph.media:
            raise ValueError("target_media must be part of the graph")
        if not isinstance(k, int) or isinstance(k, bool) or k < 1:
            raise ValueError("k must be a positive integer")
        if (
            time_limit_seconds is not None
            and time_limit_seconds < 0
        ):
            raise ValueError("time_limit_seconds must not be negative")

        deadline = None
        if time_limit_seconds is not None:
            deadline = time.monotonic() + time_limit_seconds

        candidate_media = self._candidate_media(target_media, k, deadline)
        candidate_ids = {id(media) for media in candidate_media}
        initial_vertex = self.graph.initial_vertex()
        queue = [(0, next(self._counter), initial_vertex)]
        distances = {self._state_key(initial_vertex): 0}
        parents = {}

        while queue:
            self._raise_if_timed_out(deadline)
            cost, _, vertex = heapq.heappop(queue)
            state_key = self._state_key(vertex)
            if cost != distances.get(state_key):
                continue

            if vertex.media is target_media:
                return self._build_result(vertex, cost, parents)

            for edge in self.graph.successors(vertex):
                self._raise_if_timed_out(deadline)
                next_vertex = edge.target
                if id(next_vertex.media) not in candidate_ids:
                    continue
                next_cost = cost + edge.cost
                next_key = self._state_key(next_vertex)
                if next_cost >= distances.get(next_key, float("inf")):
                    continue

                distances[next_key] = next_cost
                parents[next_key] = (state_key, vertex)
                heapq.heappush(
                    queue,
                    (next_cost, next(self._counter), next_vertex),
                )

        raise LookupError("no path to target_media exists")

    def _candidate_media(self, target_media, k, deadline):
        """Find the union of media in the k cheapest simple pairwise paths."""
        queue = []
        initial_vertex = self.graph.initial_vertex()
        for edge in self.graph.successors(initial_vertex):
            media = edge.target.media
            heapq.heappush(
                queue,
                (
                    sum(media.word_group_occurrences.values()),
                    next(self._counter),
                    (media,),
                ),
            )

        paths = []
        while queue and len(paths) < k:
            self._raise_if_timed_out(deadline)
            cost, _, path = heapq.heappop(queue)
            current = path[-1]
            if current is target_media:
                paths.append(path)
                continue

            visited = {id(media) for media in path}
            for candidate in self.graph.precomputed_successors(current):
                self._raise_if_timed_out(deadline)
                if id(candidate) in visited:
                    continue
                next_cost = cost + sum(
                    candidate.word_group_occurrences.values()
                )
                heapq.heappush(
                    queue,
                    (
                        next_cost,
                        next(self._counter),
                        path + (candidate,),
                    ),
                )

        candidate_ids = {
            id(media)
            for path in paths
            for media in path
        }
        return tuple(
            media for media in self.graph.media if id(media) in candidate_ids
        )

    def _build_result(self, vertex, cost, parents):
        """Reconstruct a path from parent links."""
        path = []
        state_key = self._state_key(vertex)
        while vertex.media is not None:
            path.append(vertex.media)
            parent = parents.get(state_key)
            if parent is None:
                break
            state_key, vertex = parent

        path.reverse()
        return PathResult(tuple(path), cost)

    @staticmethod
    def _raise_if_timed_out(deadline):
        if deadline is not None and time.monotonic() >= deadline:
            raise TimeoutError("path search exceeded its time limit")

    _counter = itertools.count()

    @staticmethod
    def _state_key(vertex):
        """Return a hashable key for a media and vocabulary state."""
        vocabulary = vertex.vocabulary
        return (
            id(vertex.media),
            frozenset(vocabulary.known_words),
            frozenset(vocabulary.word_exposures.items()),
        )
