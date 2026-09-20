
from pydantic import BaseModel


class GetMessagesUploadServer(BaseModel):
    album_id: int
    upload_url: str
    user_id: int
    group_id: int | None = None
