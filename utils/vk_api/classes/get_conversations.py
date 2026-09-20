
from pydantic import BaseModel

from .conversations import Conversation
from .messages import Message


class GetConversationsItem(BaseModel):
    conversation: Conversation
    last_message: Message


class GetConversationsResponse(BaseModel):
    count: int
    items: list[GetConversationsItem]
    unread_count: int | None = None


class GetConversations(BaseModel):
    response: GetConversationsResponse
