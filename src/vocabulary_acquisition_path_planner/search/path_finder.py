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
        media_by_id = {id(media): media for media in self.graph.media}
        cost_by_id = {
            media_id: sum(media.word_group_occurrences.values())
            for media_id, media in media_by_id.items()
        }
        successors_by_id = {}
        predecessors_by_id = {media_id: [] for media_id in media_by_id}
        for media_id, media in media_by_id.items():
            self._raise_if_timed_out(deadline)
            successors = self.graph.precomputed_successors(media)
            successors_by_id[media_id] = successors
            for successor in successors:
                predecessors_by_id[id(successor)].append(media_id)

        remaining_costs = self._remaining_costs(
            id(target_media),
            predecessors_by_id,
            cost_by_id,
            deadline,
        )
        queue = []
        initial_vertex = self.graph.initial_vertex()
        for edge in self.graph.successors(initial_vertex):
            media = edge.target.media
            media_id = id(media)
            if media_id not in remaining_costs:
                continue
            cost = cost_by_id[media_id]
            heapq.heappush(
                queue,
                (
                    cost + remaining_costs[media_id],
                    next(self._counter),
                    cost,
                    (media,),
                ),
            )

        paths = []
        while queue and len(paths) < k:
            self._raise_if_timed_out(deadline)
            _, _, cost, path = heapq.heappop(queue)
            current = path[-1]
            if current is target_media:
                paths.append(path)
                continue

            visited = {id(media) for media in path}
            for candidate in successors_by_id[id(current)]:
                self._raise_if_timed_out(deadline)
                candidate_id = id(candidate)
                if (
                    candidate_id in visited
                    or candidate_id not in remaining_costs
                ):
                    continue
                next_cost = cost + cost_by_id[candidate_id]
                heapq.heappush(
                    queue,
                    (
                        next_cost + remaining_costs[candidate_id],
                        next(self._counter),
                        next_cost,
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

    def _remaining_costs(
        self,
        target_id,
        predecessors_by_id,
        cost_by_id,
        deadline,
    ):
        """Calculate shortest remaining costs to the target in reverse."""
        queue = [(0, next(self._counter), target_id)]
        distances = {target_id: 0}
        while queue:
            self._raise_if_timed_out(deadline)
            distance, _, media_id = heapq.heappop(queue)
            if distance != distances.get(media_id):
                continue
            next_distance = distance + cost_by_id[media_id]
            for predecessor_id in predecessors_by_id[media_id]:
                self._raise_if_timed_out(deadline)
                if next_distance >= distances.get(
                    predecessor_id, float("inf")
                ):
                    continue
                distances[predecessor_id] = next_distance
                heapq.heappush(
                    queue,
                    (
                        next_distance,
                        next(self._counter),
                        predecessor_id,
                    ),
                )
        return distances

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
