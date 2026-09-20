from dataclasses import dataclass
from typing import Literal


@dataclass
class TgMessage:
    id: int
    """Unique message identifier inside this chat"""

    date: int
    """Date the message was sent in Unix time. It is always a positive number, representing a valid date."""

    chat: dict
    """Real type: Chat. Chat the message belongs to"""

    message_thread_id: int | None = None
    """Unique identifier of a message thread to which the message belongs; for supergroups only"""

    from_user: dict | None = None
    """Real type: User. Sender of the message; empty for messages sent to channels. For backward compatibility, the field contains a fake
    sender user in non-channel chats, if the message was sent on behalf of a chat."""

    sender_chat: dict | None = None
    """Real type: Chat. Sender of the message, sent on behalf of a chat. For example, the channel itself for channel posts, the
    supergroup itself for messages from anonymous group administrators, the linked channel for messages automatically forwarded to the
    discussion group. For backward compatibility, the field from contains a fake sender user in non-channel chats, if the message was
    sent on behalf of a chat."""

    sender_boost_count: int | None = None
    """If the sender of the message boosted the chat, the number of boosts added by the user"""

    sender_business_bot: dict | None = None
    """Real type: User. The bot that actually sent the message on behalf of the business account. Available only for outgoing messages
    sent on behalf of the connected business account."""

    business_connection_id: str | None = None
    """Unique identifier of the business connection from which the message was received. If non-empty, the message belongs to a chat of
    the corresponding business account that is independent from any potential bot chat which might share the same identifier."""

    forward_origin: dict | None = None
    """Real type: MessageOrigin. Information about the original message for forwarded messages"""

    is_topic_message: Literal[True] | None = None
    """True, if the message is sent to a forum topic"""

    is_automatic_forward: Literal[True] | None = None
    """True, if the message is a channel post that was automatically forwarded to the connected discussion group"""

    reply_to_message: dict | None = None
    """Real type: Message. For replies in the same chat and message thread, the original message. Note that the Message object in this
    field will not contain further reply_to_message fields even if it itself is a reply."""

    external_reply: dict | None = None
    """Real type: ExternalReplyInfo. Information about the message that is being replied to, which may come from another chat or forum
    topic"""

    quote: dict | None = None
    """Real type: TextQuote. For replies that quote part of the original message, the quoted part of the message"""

    reply_to_story: dict | None = None
    """Real type: Story. For replies to a story, the original story"""

    via_bot: dict | None = None
    """Real type: User. Bot through which the message was sent"""

    edit_date: int | None = None
    """Date the message was last edited in Unix time"""

    has_protected_content: Literal[True] | None = None
    """True, if the message can't be forwarded"""

    is_from_offline: Literal[True] | None = None
    """True, if the message was sent by an implicit action, for example, as an away or a greeting business message, or as a scheduled
    message"""

    media_group_id: str | None = None
    """The unique identifier of a media message group this message belongs to"""

    author_signature: str | None = None
    """Signature of the post author for messages in channels, or the custom title of an anonymous group administrator"""

    text: str | None = None
    """For text messages, the actual UTF-8 text of the message"""

    entities: list[dict] | None = None
    """Real type: MessageEntity. For text messages, special entities like usernames, URLs, bot commands, etc. that appear in the text"""

    link_preview_options: dict | None = None
    """Real type: LinkPreviewOptions. Options used for link preview generation for the message, if it is a text message and link preview
    options were changed"""

    effect_id: str | None = None
    """Unique identifier of the message effect added to the message"""

    animation: dict | None = None
    """Real type: Animation. Message is an animation, information about the animation. For backward compatibility, when this field is
    set, the document field will also be set"""

    audio: dict | None = None
    """Real type: Audio. Message is an audio file, information about the file"""

    document: dict | None = None
    """Real type: Document. Message is a general file, information about the file"""

    paid_media: dict | None = None
    """Real type: PaidMediaInfo. Message contains paid media; information about the paid media"""

    photo: list[dict] | None = None
    """Real type: PhotoSize. Message is a photo, available sizes of the photo"""

    sticker: dict | None = None
    """Real type: Sticker. Message is a sticker, information about the sticker"""

    story: dict | None = None
    """Real type: Story. Message is a forwarded story"""

    video: dict | None = None
    """Real type: Video. Message is a video, information about the video"""

    video_note: dict | None = None
    """Real type: VideoNote. Message is a video note, information about the video message"""

    voice: dict | None = None
    """Real type: Voice. Message is a voice message, information about the file"""

    caption: str | None = None
    """Caption for the animation, audio, document, paid media, photo, video or voice"""

    caption_entities: list[dict] | None = None
    """Real type: MessageEntity. For messages with a caption, special entities like usernames, URLs, bot commands, etc. that appear in
    the caption"""

    show_caption_above_media: Literal[True] | None = None
    """True, if the caption must be shown above the message media"""

    has_media_spoiler: Literal[True] | None = None
    """True, if the message media is covered by a spoiler animation"""

    contact: dict | None = None
    """Real type: Contact. Message is a shared contact, information about the contact"""

    dice: dict | None = None
    """Real type: Dice. Message is a dice with random value"""

    game: dict | None = None
    """Real type: Game."""

    poll: dict | None = None
    """Real type: Poll. Message is a native poll, information about the poll"""

    venue: dict | None = None
    """Real type: Venue. Message is a venue, information about the venue. For backward compatibility, when this field is set, the
    location field will also be set"""

    location: dict | None = None
    """Real type: Location. Message is a shared location, information about the location"""

    new_chat_members: list[dict] | None = None
    """Real type: User. New members that were added to the group or supergroup and information about them (the bot itself may be one of
    these members)"""

    left_chat_member: dict | None = None
    """Real type: User. A member was removed from the group, information about them (this member may be the bot itself)"""

    new_chat_title: str | None = None
    """A chat title was changed to this value"""

    new_chat_photo: list[dict] | None = None
    """Real type: PhotoSize. A chat photo was change to this value"""

    delete_chat_photo: Literal[True] | None = None
    """Service message: the chat photo was deleted"""

    group_chat_created: Literal[True] | None = None
    """Service message: the group has been created"""

    supergroup_chat_created: Literal[True] | None = None
    """Service message: the supergroup has been created. This field can't be received in a message coming through updates, because bot
    can't be a member of a supergroup when it is created. It can only be found in reply_to_message if someone replies to a very first
    message in a directly created supergroup."""

    channel_chat_created: Literal[True] | None = None
    """Service message: the channel has been created. This field can't be received in a message coming through updates, because bot can't
    be a member of a channel when it is created. It can only be found in reply_to_message if someone replies to a very first message
    in a channel."""

    message_auto_delete_timer_changed: dict | None = None
    """Real type: MessageAutoDeleteTimerChanged. Service message: auto-delete timer settings changed in the chat"""

    migrate_to_chat_id: int | None = None
    """The group has been migrated to a supergroup with the specified identifier. This number may have more than 32 significant bits and
    some programming languages may have difficulty/silent defects in interpreting it. But it has at most 52 significant bits, so a
    signed 64-bit integer or double-precision float type are safe for storing this identifier."""

    migrate_from_chat_id: int | None = None
    """The supergroup has been migrated from a group with the specified identifier. This number may have more than 32 significant bits
    and some programming languages may have difficulty/silent defects in interpreting it. But it has at most 52 significant bits, so a
    signed 64-bit integer or double-precision float type are safe for storing this identifier."""

    pinned_message: dict | None = None
    """Real type: MaybeInaccessibleMessage. Specified message was pinned. Note that the Message object in this field will not contain
    further reply_to_message fields even if it itself is a reply."""

    invoice: dict | None = None
    """Real type: Invoice."""

    successful_payment: dict | None = None
    """Real type: SuccessfulPayment."""

    refunded_payment: dict | None = None
    """Real type: RefundedPayment."""

    users_shared: dict | None = None
    """Real type: UsersShared. Service message: users were shared with the bot"""

    chat_shared: dict | None = None
    """Real type: ChatShared. Service message: a chat was shared with the bot"""

    connected_website: str | None = None
    """"""

    write_access_allowed: dict | None = None
    """Real type: WriteAccessAllowed. Service message: the user allowed the bot to write messages after adding it to the attachment or
    side menu, launching a Web App from a link, or accepting an explicit request from a Web App sent by the method requestWriteAccess"""

    passport_data: dict | None = None
    """Real type: PassportData. Telegram Passport data"""

    proximity_alert_triggered: dict | None = None
    """Real type: ProximityAlertTriggered. Service message. A user in the chat triggered another user's proximity alert while sharing
    Live Location."""

    boost_added: dict | None = None
    """Real type: ChatBoostAdded. Service message: user boosted the chat"""

    chat_background_set: dict | None = None
    """Real type: ChatBackground. Service message: chat background set"""

    forum_topic_created: dict | None = None
    """Real type: ForumTopicCreated. Service message: forum topic created"""

    forum_topic_edited: dict | None = None
    """Real type: ForumTopicEdited. Service message: forum topic edited"""

    forum_topic_closed: dict | None = None
    """Real type: ForumTopicClosed. Service message: forum topic closed"""

    forum_topic_reopened: dict | None = None
    """Real type: ForumTopicReopened. Service message: forum topic reopened"""

    general_forum_topic_hidden: dict | None = None
    """Real type: GeneralForumTopicHidden. Service message: the 'General' forum topic hidden"""

    general_forum_topic_unhidden: dict | None = None
    """Real type: GeneralForumTopicUnhidden. Service message: the 'General' forum topic unhidden"""

    giveaway_created: dict | None = None
    """Real type: GiveawayCreated. Service message: a scheduled giveaway was created"""

    giveaway: dict | None = None
    """Real type: Giveaway. The message is a scheduled giveaway message"""

    giveaway_winners: dict | None = None
    """Real type: GiveawayWinners. A giveaway with public winners was completed"""

    giveaway_completed: dict | None = None
    """Real type: GiveawayCompleted. Service message: a giveaway without public winners was completed"""

    video_chat_scheduled: dict | None = None
    """Real type: VideoChatScheduled. Service message: video chat scheduled"""

    video_chat_started: dict | None = None
    """Real type: VideoChatStarted. Service message: video chat started"""

    video_chat_ended: dict | None = None
    """Real type: VideoChatEnded. Service message: video chat ended"""

    video_chat_participants_invited: dict | None = None
    """Real type: VideoChatParticipantsInvited. Service message: new participants invited to a video chat"""

    web_app_data: dict | None = None
    """Real type: WebAppData. Service message: data sent by a Web App"""

    reply_markup: dict | None = None
    """Real type: InlineKeyboardMarkup. Inline keyboard attached to the message. login_url buttons are represented as ordinary url
    buttons."""
