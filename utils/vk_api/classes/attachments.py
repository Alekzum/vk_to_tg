import datetime
from typing import Any

from pydantic import BaseModel


class Image(BaseModel):
    url: str
    width: int
    height: int


class Sticker(BaseModel):
    inner_type: str
    sticker_id: int
    product_id: int
    is_allowed: bool
    images: list[Image]
    images_with_background: list[Image]


class AudioMessage(BaseModel):
    duration: int
    id: int
    link_mp3: str
    link_ogg: str
    owner_id: int
    access_key: str
    transcript: str
    transcript_state: str
    waveform: list[int]


class Size(BaseModel):
    height: int
    type: str
    width: int
    url: str


class OrigPhoto(BaseModel):
    height: int
    type: str
    url: str
    width: int


class Photo(BaseModel):
    album_id: int
    date: datetime.datetime
    id: int
    owner_id: int
    sizes: list[Size]
    text: str
    user_id: int
    web_view_token: str | None = None
    has_tags: bool
    orig_photo: OrigPhoto | None = None


class PhotoById(BaseModel):
    id: int
    album_id: int
    owner_id: int
    user_id: int
    text: str
    date: datetime.datetime
    has_tags: bool
    thumb_hash: str
    sizes: list[Size]
    width: int | None = None
    height: int | None = None


class Link(BaseModel):
    url: str
    title: str
    caption: str
    photo: Photo
    target: str
    is_favorite: bool


class Attachment(BaseModel):
    type: str
    raw: dict[str, Any]
    media: Sticker | AudioMessage | Link | Photo | Any | None = None

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(type=kwargs["type"], raw=kwargs, media=kwargs[kwargs["type"]])
