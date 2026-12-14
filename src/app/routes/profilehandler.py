import os
from fastapi import APIRouter, Depends, HTTPException

from app.models import (
    DirectionalPathSelection,
    Preferences,
    Profile,
    ProfileNameUpdate,
    ReadBook,
)
from app.services import fake_data, real_data

# Si USE_FAKE_DATA=1 dans le terminal, on utilise fake_data, sinon real_data
USE_FAKE = os.getenv("USE_FAKE_DATA", "0") == "1"
data_service = fake_data if USE_FAKE else real_data

router = APIRouter(prefix="/api", tags=["profile"])


def get_profile_data():
    return data_service


@router.get("/profile", response_model=Profile)
def get_profile(profile_data=Depends(get_profile_data)):
    return profile_data.get_profile()


@router.put("/profile", response_model=Profile)
def update_profile(
    profile_update: ProfileNameUpdate,
    profile_data=Depends(get_profile_data),
):
    name = profile_update.name.strip()
    if not name:
        raise HTTPException(status_code=422, detail="Profile name cannot be empty")
    profile_data.save_profile_name(name)
    return profile_data.get_profile()


@router.get("/read-books", response_model=list[ReadBook])
def get_read_books(profile_data=Depends(get_profile_data)):
    return profile_data.get_read_books()


def _set_read_book_state(book_id: int, is_read: bool):
    try:
        real_data.set_book_read_state(book_id, is_read)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Book not found") from exc
    return {"id": str(book_id), "is_read": is_read}


@router.put("/read-books/{book_id}")
def mark_book_as_read(book_id: int):
    return _set_read_book_state(book_id, True)


@router.delete("/read-books/{book_id}")
def mark_book_as_unread(book_id: int):
    return _set_read_book_state(book_id, False)


@router.get("/current-path", response_model=DirectionalPathSelection | None)
def get_current_path(profile_data=Depends(get_profile_data)):
    return profile_data.get_current_path()


@router.put("/current-path", response_model=DirectionalPathSelection)
def save_current_path(
    path: DirectionalPathSelection,
    profile_data=Depends(get_profile_data),
):
    return profile_data.save_current_path(path)


@router.get("/preferences", response_model=Preferences)
def get_preferences(profile_data=Depends(get_profile_data)):
    return profile_data.get_preferences()


@router.put("/preferences", response_model=Preferences)
def save_preferences(
    new_preferences: Preferences,
    profile_data=Depends(get_profile_data),
):
    return profile_data.save_preferences(new_preferences)