from app.models import (
    DirectionalPathSelection, Graph, Link, Node, PathSummary, Preferences,
    Profile, ReadBook, VocabularyPoint,
)

_preferences = Preferences(genres=["Fantasy", "Classics"], favorite_books=["narnia"])
_profile_name = "Camille"
_current_path: DirectionalPathSelection | None = None


def get_profile() -> Profile:
    words = [2100, 2380, 2650, 2900, 3050, 3200]
    months = ["June", "July", "August", "September", "October", "November"]
    return Profile(
        name=_profile_name,
        member_since="June 2026",
        level="B2",
        known_words=3200,
        nb_read_books= 14,
        history=[VocabularyPoint(month=month, known_words=value)
                 for month, value in zip(months, words)],
    )


def save_profile_name(name: str) -> None:
    global _profile_name
    _profile_name = name


def get_read_books() -> list[ReadBook]:
    return [
        ReadBook(id="11", title="Alice's Adventures in Wonderland",
                 author="Lewis Carroll", level="unknown", completed_at="2026-10-07",
                 learned_words=0, cover_url="unknown"),
    ]


def get_current_path() -> DirectionalPathSelection | None:
    return _current_path


def save_current_path(path: DirectionalPathSelection) -> DirectionalPathSelection:
    global _current_path
    _current_path = path
    return _current_path


def get_graph(target_id: str) -> Graph | None:
    if target_id != "pride-and-prejudice":
        return None                      # cible inconnue
    return Graph(
        nodes=[
            Node(id="charlottes-web", title="Charlotte's Web", author="E. B. White", level="A2",
                 pages=184, known_percentage=92, new_words=150),
            Node(id="animal-farm", title="Animal Farm", author="George Orwell", level="B1",
                 pages=112, known_percentage=85, new_words=340),
            Node(id="pride-and-prejudice", title="Pride and Prejudice", author="Jane Austen",
                 level="C1", pages=432, known_percentage=72, new_words=1250, is_target=True),
        ],
        links=[
            Link(source="charlottes-web", target="animal-farm", path_id="progressive"),
            Link(source="animal-farm", target="pride-and-prejudice", path_id="progressive"),
        ],
        paths=[
            PathSummary(id="progressive", name="Progressive path",
                        books=["charlottes-web", "animal-farm"], duration_hours=12,
                        difficulty="Easy", learned_words=700),
        ],
    )


def get_preferences() -> Preferences:
    return _preferences


def save_preferences(new_preferences: Preferences) -> Preferences:
    global _preferences
    _preferences = new_preferences
    return _preferences