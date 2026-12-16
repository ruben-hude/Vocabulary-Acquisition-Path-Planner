from pydantic import BaseModel, Field, model_validator

from vocabulary_acquisition_path_planner.search.coverage_graph import (
    DEFAULT_MIN_COVERAGE,
)


class VocabularyPoint(BaseModel):
    month: str
    known_words: int


class Profile(BaseModel):
    name: str
    member_since: str
    level: str
    known_words: int
    nb_read_books: int
    history: list[VocabularyPoint]


class ProfileNameUpdate(BaseModel):
    name: str = Field(max_length=80)


class ReadBook(BaseModel):
    id: str
    title: str
    author: str
    level: str
    completed_at: str
    learned_words: int
    cover_url: str | None = None


class DirectionalPathSelection(BaseModel):
    target_id: str = Field(min_length=1)
    book_ids: list[str] = Field(min_length=1)
    profile_coverage: float = Field(ge=0, le=1)
    coverages: list[float]
    minimum_coverage: float = Field(ge=0, le=1)

    @model_validator(mode="after")
    def validate_path(self) -> "DirectionalPathSelection":
        if self.book_ids[-1] != self.target_id:
            raise ValueError("The target must be the final book in the path")
        if len(set(self.book_ids)) != len(self.book_ids):
            raise ValueError("A path cannot contain the same book more than once")
        if len(self.coverages) != len(self.book_ids) - 1:
            raise ValueError("A path must have one coverage per book transition")
        if any(not book_id.strip() for book_id in self.book_ids):
            raise ValueError("Book IDs cannot be empty")
        if any(not 0 <= coverage <= 1 for coverage in self.coverages):
            raise ValueError("Coverages must be between 0 and 1")
        coverage_scores = [self.profile_coverage, *self.coverages]
        if abs(min(coverage_scores) - self.minimum_coverage) > 1e-9:
            raise ValueError("Minimum coverage must match the path's lowest coverage")
        return self


class Preferences(BaseModel):
    genres: list[str]
    favorite_books: list[str]
    min_coverage: float = Field(
        default=DEFAULT_MIN_COVERAGE,
        ge=0.0,
        le=1.0,
    )


class Node(BaseModel):
    id: str
    title: str
    author: str
    level: str
    pages: int
    known_percentage: float
    new_words: int
    is_target: bool = False


class Link(BaseModel):
    source: str
    target: str
    path_id: str


class PathSummary(BaseModel):
    id: str
    name: str
    books: list[str]
    duration_hours: int
    difficulty: str
    learned_words: int


class Graph(BaseModel):
    nodes: list[Node]
    links: list[Link]
    paths: list[PathSummary]