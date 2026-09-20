import datetime
from typing import Optional, cast

from pydantic import BaseModel, Field

from .attachments import Attachment
from .enums import MessageActionType


class Reaction(BaseModel):
    reaction_id: int
    count: int
    user_ids: list[int]


class Photo(BaseModel):
    photo_50: str
    photo_100: str
    photo_200: str


class BaseMessageAction(BaseModel):
    type: MessageActionType


# With user
class BaseMessageActionWithUser(BaseMessageAction):
    member_id: int
    email: str | None = None


class MessageActionChatInviteUser(BaseMessageActionWithUser): ...


class MessageActionChatKickUser(BaseMessageActionWithUser): ...


# With message
class BaseMessageActionWithMessage(BaseMessageAction):
    message: str


class MessageActionChatPinMessage(
    BaseMessageActionWithUser, BaseMessageActionWithMessage,
): ...


class MessageActionChatUnpinMessage(
    BaseMessageActionWithUser, BaseMessageActionWithMessage,
): ...


# With text
class BaseMessageActionWithText(BaseMessageAction):
    text: str


class MessageActionChatCreate(BaseMessageActionWithText): ...


class MessageActionChatTitleUpdate(BaseMessageActionWithText): ...


# With photo
class BaseMessageActionWithPhoto(BaseMessageAction):
    photo_: Photo = Field(alias="photo")

    @property
    def photo(self) -> Photo:
        if self.photo is None or not self.photo:
            raise TypeError(f"Excepted photo, got {self.photo}!")
        return Photo.model_validate(self.photo_)


class MessageActionChatPhotoUpdate(BaseMessageActionWithPhoto): ...


class MessageActionChatPhotoRemove(BaseMessageAction): ...


class MessageActionChatInviteUserByLink(BaseMessageAction): ...


class MessageAction(
    MessageActionChatInviteUser,
    MessageActionChatKickUser,
    MessageActionChatPinMessage,
    MessageActionChatUnpinMessage,
    MessageActionChatCreate,
    MessageActionChatTitleUpdate,
    MessageActionChatPhotoUpdate,
    MessageActionChatPhotoRemove,
    MessageActionChatInviteUserByLink,
):
    pass


class MessageAction_(BaseModel):
    type: MessageActionType
    message: str | None = None
    member_id_: int | None = Field(None, alias="member_id")
    text_: str | None = Field(None, alias="text")
    email_: str | None = Field(None, alias="email")
    photo_: dict | None = Field(None, alias="photo")

    @property
    def photo(self) -> None | Photo:
        if self.photo_ is None or not self.photo_:
            return None
        return Photo(**self.photo_)

    @property
    def email(self):
        if self.type == MessageActionType.CHAT_KICK_USER:
            assert isinstance(self.member_id, int), "wtf"
            if self.member_id >= 0:
                return None
        if self.type != MessageActionType.CHAT_INVITE_USER:
            return None
        email = cast("str", self.email_)
        return email

    @property
    def text(self):
        if self.type not in {
            MessageActionType.CHAT_CREATE,
            MessageActionType.CHAT_TITLE_UPDATE,
        }:
            raise AttributeError("Unknown attribute")
        text = cast("str", self.text_)
        return text

    @property
    def member_id(self) -> int | None:
        if self.type not in {
            MessageActionType.CHAT_INVITE_USER,
            MessageActionType.CHAT_KICK_USER,
            MessageActionType.CHAT_PIN_MESSAGE,
            MessageActionType.CHAT_UNPIN_MESSAGE,
        }:
            return None
        member_id = cast("int", self.member_id_)
        return member_id


class BaseMessage(BaseModel):
    attachments: list[Attachment]
    text: str
    conversation_message_id: int
    from_id: int
    forwarded_messages: list["ForwardMessage"] = Field(
        alias="fwd_messages", default_factory=lambda: list(),
    )
    reply_message: Optional["ReplyMessage"] = None


class ForwardMessage(BaseMessage):
    pass
    # attachments: List[Attachment]
    # text: str
    # conversation_message_id: int
    # from_id: int
    # fwd_messages: "List[ForwardMessage]" = Field(default_factory=lambda: list())
    # reply_message: "Optional[ReplyMessage]" = None


class ReplyMessage(ForwardMessage):
    # pass
    inner_date: datetime.datetime = Field(..., alias="date")
    from_id: int
    id: int
    peer_id: int

    @property
    def date(self):
        return self.inner_date + datetime.timedelta(hours=4)

    @property
    def link(self):
        return f"https://web.vk.me/convo/{self.peer_id}?cmdif={self.conversation_message_id}"


class Action(BaseModel):
    label: str
    type: str
    payload: str


class Button(BaseModel):
    action: Action
    color: str


class Keyboard(BaseModel):
    one_time: bool
    buttons: list[list[Button]]
    author_id: int
    inline: bool


class Message(ReplyMessage):
    # date: datetime.datetime
    # from_id: int
    # id: int
    # peer_id: int
    version: int
    out: int
    important: bool
    is_hidden: bool
    random_id: int | None = None
    action: MessageAction_ | MessageAction | None = None
    reactions: list[Reaction] | None = None
    last_reaction_id: int | None = None
    update_time: int | None = None
    keyboard: Keyboard | None = None
