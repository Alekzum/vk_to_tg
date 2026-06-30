from typing import Literal, List, Optional
import datetime
from enum import IntEnum
from pydantic import BaseModel


class Peer(BaseModel):
    id: int
    type: Literal["chat", "group", "user", "email"]
    local_id: int


class SortId(BaseModel):
    major_id: int
    minor_id: int


class NotAllowedWriteReason(IntEnum):
    BLOCKED = 18
    USER_IN_BLACKLIST = 900
    DISALLOWED_FROM_GROUPS = 901
    DISALLOWED_BY_SETTINGS = 902
    DISABLED_MESSAGES = 915
    BLOCKED_MESSAGES = 916
    NO_CHAT = 917
    NO_EMAIL = 918
    NO_ACCESS = 203
    

class CanWrite(BaseModel):
    allowed: bool
    reason: Optional[NotAllowedWriteReason] = None


class PinnedMessage(BaseModel):
    conversation_message_id: int
    id: int
    date: int
    from_id: int
    peer_id: int
    text: str
    attachments: List


class Photo(BaseModel):
    photo_50: str
    photo_100: str
    photo_200: str
    photo_base: Optional[str] = None
    is_default_photo: bool
    is_default_call_photo: bool


class Acl(BaseModel):
    can_change_info: bool
    can_change_invite_link: bool
    can_change_pin: bool
    can_invite: bool
    can_promote_users: bool
    can_see_invite_link: bool
    can_moderate: bool
    can_copy_chat: bool
    can_call: bool
    can_use_mass_mentions: bool
    can_change_style: bool
    can_send_reactions: bool


class ChatSettings(BaseModel):
    members_count: int
    title: str
    pinned_messages_count: int
    state: Literal["in", "kicked", "left"]
    photo: Optional[Photo] = None
    owner_id: int
    active_ids: List
    is_group_channel: bool
    acl: Acl
    is_service: bool
    pinned_message: Optional[PinnedMessage] = None
    admin_ids: Optional[List[int]] = None
    description: Optional[str] = None
    is_disappearing: Optional[bool] = None
    type_mask: Optional[int] = None


class PushSettings(BaseModel):
    disabled_until: Optional[datetime.datetime] = None
    disabled_forever: bool = False
    no_sound: bool = False


class Action(BaseModel):
    label: str
    type: str
    payload: str


class Button(BaseModel):
    action: Action
    color: str


class Keyboard(BaseModel):
    one_time: bool
    buttons: List[List[Button]]
    author_id: int
    inline: bool


class CurrentKeyboard(BaseModel):
    one_time: bool
    buttons: List[List[Button]]
    author_id: int
    inline: bool


class Conversation(BaseModel):
    peer: Peer
    in_read: int
    out_read: int
    unread_count: int = 0
    important: bool
    unanswered: bool = False
    push_settings: PushSettings
    can_write: CanWrite
    
    last_message_id: int
    last_conversation_message_id: int
    in_read_cmid: int
    out_read_cmid: int
    version: int
    is_marked_unread: bool
    can_send_money: Optional[bool] = None
    can_receive_money: Optional[bool] = None
    peer_flags: int
    chat_settings: Optional[ChatSettings] = None
    style: Optional[str] = None
    sort_id: Optional[SortId] = None
    current_keyboard: Optional[CurrentKeyboard] = None
