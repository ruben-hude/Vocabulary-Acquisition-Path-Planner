"""Precomputed graph of documents connected by word-family similarity."""

from collections import defaultdict, deque
from math import isfinite
from typing import Iterable, Mapping


DEFAULT_DOCUMENT_NEIGHBOR_LIMIT = 5
DEFAULT_PROFILE_COVERAGE_THRESHOLD = 0.80


class DocumentGraph:
    """Build a symmetric top-k graph and search it with breadth-first search."""

    def __init__(
        self,
        documents: Mapping[str, Iterable[str]],
        neighbor_limit: int = DEFAULT_DOCUMENT_NEIGHBOR_LIMIT,
        adjacency: Mapping[str, Mapping[str, float]] | None = None,
    ):
        if (
            not isinstance(neighbor_limit, int)
            or isinstance(neighbor_limit, bool)
            or neighbor_limit < 1
        ):
            raise ValueError("neighbor_limit must be a positive integer")
        if not isinstance(documents, Mapping):
            raise ValueError("documents must be a mapping")

        normalized_documents = {}
        for document_id, families in documents.items():
            if not isinstance(document_id, str) or not document_id:
                raise ValueError("document IDs must be non-empty strings")
            if isinstance(families, str):
                raise ValueError("document families must be an iterable of IDs")
            family_set = frozenset(families)
            if any(not isinstance(family, str) or not family for family in family_set):
                raise ValueError("word-family IDs must be non-empty strings")
            normalized_documents[document_id] = family_set

        self.documents = normalized_documents
        self.neighbor_limit = neighbor_limit
        self.inverted_index = self._build_inverted_index()
        if adjacency is None:
            self.adjacency = self._build_adjacency()
        else:
            self.adjacency = self._validate_adjacency(adjacency)

    def _build_inverted_index(self) -> dict[str, frozenset[str]]:
        postings: dict[str, set[str]] = defaultdict(set)
        for document_id, families in self.documents.items():
            for family in families:
                postings[family].add(document_id)
        return {
            family: frozenset(document_ids)
            for family, document_ids in postings.items()
        }

    def _build_adjacency(self) -> dict[str, dict[str, float]]:
        best_neighbors: dict[str, dict[str, float]] = {
            document_id: {} for document_id in self.documents
        }

        for document_id in sorted(self.documents):
            family_set = self.documents[document_id]
            overlap_counts: dict[str, int] = defaultdict(int)
            for family in family_set:
                for candidate_id in self.inverted_index.get(family, ()):
                    if candidate_id > document_id:
                        overlap_counts[candidate_id] += 1

            for candidate_id, overlap_count in overlap_counts.items():
                candidate_size = len(self.documents[candidate_id])
                union_size = len(family_set) + candidate_size - overlap_count
                similarity = overlap_count / union_size
                self._keep_top_neighbor(
                    best_neighbors[document_id],
                    candidate_id,
                    similarity,
                )
                self._keep_top_neighbor(
                    best_neighbors[candidate_id],
                    document_id,
                    similarity,
                )

        adjacency: dict[str, dict[str, float]] = {
            document_id: {} for document_id in self.documents
        }
        for document_id, neighbors in best_neighbors.items():
            for neighbor_id, similarity in neighbors.items():
                adjacency[document_id][neighbor_id] = similarity
                adjacency[neighbor_id][document_id] = similarity

        return {
            document_id: dict(sorted(neighbors.items()))
            for document_id, neighbors in adjacency.items()
        }

    def _keep_top_neighbor(
        self,
        neighbors: dict[str, float],
        candidate_id: str,
        similarity: float,
    ) -> None:
        """Keep the top candidates, breaking equal-score ties by ID."""
        if len(neighbors) < self.neighbor_limit:
            neighbors[candidate_id] = similarity
            return

        worst_id = max(
            neighbors,
            key=lambda neighbor_id: (-neighbors[neighbor_id], neighbor_id),
        )
        if (-similarity, candidate_id) < (
            -neighbors[worst_id],
            worst_id,
        ):
            del neighbors[worst_id]
            neighbors[candidate_id] = similarity

    def _validate_adjacency(
        self,
        adjacency: Mapping[str, Mapping[str, float]],
    ) -> dict[str, dict[str, float]]:
        if not isinstance(adjacency, Mapping) or set(adjacency) != set(
            self.documents
        ):
            raise ValueError("adjacency must contain every document ID")

        normalized: dict[str, dict[str, float]] = {}
        for document_id, neighbors in adjacency.items():
            if not isinstance(neighbors, Mapping):
                raise ValueError("each adjacency entry must be a mapping")
            normalized[document_id] = {}
            for neighbor_id, similarity in neighbors.items():
                if (
                    neighbor_id not in self.documents
                    or neighbor_id == document_id
                    or not isinstance(similarity, (int, float))
                    or isinstance(similarity, bool)
                    or not isfinite(similarity)
                    or not 0 < similarity <= 1
                ):
                    raise ValueError("adjacency contains an invalid edge")
                normalized[document_id][neighbor_id] = float(similarity)

        for document_id, neighbors in normalized.items():
            for neighbor_id, similarity in neighbors.items():
                if normalized[neighbor_id].get(document_id) != similarity:
                    raise ValueError("adjacency must contain symmetric edges")

        return {
            document_id: dict(sorted(neighbors.items()))
            for document_id, neighbors in normalized.items()
        }

    def profile_similarity_scores(
        self,
        known_families: Iterable[str],
        excluded_document_ids: Iterable[str] = (),
    ) -> dict[str, float]:
        """Return document-family coverage scores for an initial profile."""
        excluded = set(excluded_document_ids)
        overlap_counts: dict[str, int] = defaultdict(int)
        for family in set(known_families):
            for document_id in self.inverted_index.get(family, ()):
                if document_id not in excluded:
                    overlap_counts[document_id] += 1

        scores = {}
        for document_id, overlap_count in overlap_counts.items():
            document_size = len(self.documents[document_id])
            if document_size:
                scores[document_id] = overlap_count / document_size
        return dict(sorted(scores.items()))

    def profile_neighbors(
        self,
        known_families: Iterable[str],
        excluded_document_ids: Iterable[str] = (),
        coverage_threshold: float = DEFAULT_PROFILE_COVERAGE_THRESHOLD,
    ) -> tuple[str, ...]:
        """Return unread documents meeting the profile coverage threshold."""
        if (
            not isfinite(coverage_threshold)
            or not 0 < coverage_threshold <= 1
        ):
            raise ValueError("coverage_threshold must be between 0 and 1")
        scores = self.profile_similarity_scores(
            known_families,
            excluded_document_ids,
        )
        return tuple(
            document_id
            for document_id, score in scores.items()
            if score >= coverage_threshold
        )

    def shortest_path(
        self,
        start_document_ids: Iterable[str],
        target_document_id: str,
        excluded_document_ids: Iterable[str] = (),
    ) -> tuple[str, ...] | None:
        """Find a minimum-edge path from any start document to the target."""
        if target_document_id not in self.documents:
            raise ValueError("target_document_id must be in the graph")

        excluded = set(excluded_document_ids)
        if target_document_id in excluded:
            return None

        starts = sorted(
            {
                document_id
                for document_id in start_document_ids
                if document_id in self.documents and document_id not in excluded
            }
        )
        if target_document_id in starts:
            return (target_document_id,)

        parents: dict[str, str | None] = {
            document_id: None for document_id in starts
        }
        queue = deque(starts)
        while queue:
            document_id = queue.popleft()
            for neighbor_id in self.adjacency[document_id]:
                if neighbor_id in excluded or neighbor_id in parents:
                    continue
                parents[neighbor_id] = document_id
                if neighbor_id == target_document_id:
                    return self._reconstruct_path(parents, neighbor_id)
                queue.append(neighbor_id)
        return None

    @staticmethod
    def _reconstruct_path(
        parents: Mapping[str, str | None],
        document_id: str,
    ) -> tuple[str, ...]:
        path = []
        current_id: str | None = document_id
        while current_id is not None:
            path.append(current_id)
            current_id = parents[current_id]
        path.reverse()
        return tuple(path)

    def to_dict(self) -> dict[str, object]:
        """Serialize document sets and the precalculated adjacency list."""
        return {
            "neighbor_limit": self.neighbor_limit,
            "documents": {
                document_id: sorted(families)
                for document_id, families in sorted(self.documents.items())
            },
            "adjacency": {
                document_id: neighbors
                for document_id, neighbors in sorted(self.adjacency.items())
            },
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, object]) -> "DocumentGraph":
        """Load a serialized graph without recalculating its edges."""
        if not isinstance(data, Mapping):
            raise ValueError("document graph data must be a mapping")
        documents = data.get("documents")
        adjacency = data.get("adjacency")
        neighbor_limit = data.get("neighbor_limit")
        if (
            not isinstance(documents, Mapping)
            or not isinstance(adjacency, Mapping)
            or not isinstance(neighbor_limit, int)
        ):
            raise ValueError("document graph data is incomplete")
        return cls(
            documents,
            neighbor_limit,
            adjacency=adjacency,
        )

    def edges(self) -> tuple[tuple[str, str, float], ...]:
        """Return each undirected edge once, sorted by document IDs."""
        return tuple(
            (document_id, neighbor_id, similarity)
            for document_id, neighbors in sorted(self.adjacency.items())
            for neighbor_id, similarity in sorted(neighbors.items())
            if document_id < neighbor_id
        )
