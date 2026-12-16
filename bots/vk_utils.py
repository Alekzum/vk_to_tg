import datetime
import html
import json
import re
from typing import TYPE_CHECKING, Any

from structlog import getLogger
from vk_api.exceptions import ApiError
from vk_api.longpoll import Event

from utils.config import CHATS_BLACKLIST
from utils.interface.vk_interface import add_pair, get_tg_id, get_vk_id
from utils.vk_api import VKApi
from utils.vk_api.cache import CacheMethods
from utils.vk_api.classes import (
    Attachment,
    ForwardMessage,
    Message,
    ReplyMessage,
)
from utils.vk_api.classes.messages import MessageAction, MessageActionType

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

type attachment_func_return_type = str | tuple[str, str]


async def get_dialog_string(
    message: Message, api: VKApi, include_msg_id: bool = False,
) -> str:
    """Returns message's dialog info
    - full info example: [ЛС] [Dialog Title / Sender Full Name] (ID:123123123)
    - less info example: [Dialog Title / Sender Full Name].
    """
    cache = CacheMethods(api)

    peer_id = message.peer_id
    sender_id = message.from_id

    if peer_id > 2000000000:
        mark = ""
    elif peer_id > 0:
        mark = "[ЛС] "
    else:
        mark = ""
    mark = "" if peer_id > 2000000000 else "[ЛС] "

    try:
        chat = await cache.get_dialog(peer_id)
    except ApiError as ex:
        logger.warning(f"catch {ex}")
        chat = "*unknown*"

    sender = await cache.get_dialog(sender_id)
    return f"{mark}[{chat} / {sender}]" + (
        " (ID:{event.message_id})" if include_msg_id else ""
    )


async def action_to_string(action: MessageAction, api: VKApi) -> str:
    cache = CacheMethods(api)
    chat_photo_update = "Обновил фото беседы"
    chat_photo_remove = "Убрал фото беседы"
    chat_create = "Создал беседу с названием «{action.text}»"
    chat_title_update = "Изменил название беседы на «{action.text}»"

    async def chat_invite_user() -> str:
        assert action.member_id is not None
        return f"Приглашен {action.email or await cache.get_user(action.member_id)}"

    async def chat_kick_user() -> str:
        assert action.member_id is not None
        return f"Выгнан {action.email or await cache.get_user(action.member_id)}"

    chat_pin_message = "Закрепил/а сообщение {action.message}"
    chat_unpin_message = "Открепил сообщение"
    chat_invite_user_by_link = "Зашёл в беседу по ссылке"
    default = '•Неизвестное действие "{action.type}"•'

    translate_dict: dict[
        MessageActionType,
        str | Callable[[], Awaitable[str]],
    ] = {
        MessageActionType.CHAT_PHOTO_UPDATE: chat_photo_update,
        MessageActionType.CHAT_PHOTO_REMOVE: chat_photo_remove,
        MessageActionType.CHAT_CREATE: chat_create,
        MessageActionType.CHAT_TITLE_UPDATE: chat_title_update,
        MessageActionType.CHAT_INVITE_USER: chat_invite_user,
        MessageActionType.CHAT_KICK_USER: chat_kick_user,
        MessageActionType.CHAT_PIN_MESSAGE: chat_pin_message,
        MessageActionType.CHAT_UNPIN_MESSAGE: chat_unpin_message,
        MessageActionType.CHAT_INVITE_USER_BY_LINK: chat_invite_user_by_link,
    }

    _type = action.type
    thing = translate_dict.get(_type, default)
    if isinstance(thing, str):
        return thing.format(action=action)
    result_str: str = await thing()

    return result_str


async def get_attachment_info(attachment: Attachment) -> tuple[str, str]:
    """Return media's url and this type."""

    def clean_url(url: str) -> str:
        if url.count("?") != 1:
            return url
        url_result, raw_chunks = url.split("?")
        url_result += "?"
        arguments_to_replace = {
            "no_preview": "0",
        }
        for chunk in iter(raw_chunks.split("&")):
            argument = chunk.split("=")[0]
            if argument in arguments_to_replace:
                url_result += argument + "=" + arguments_to_replace[argument] + "&"
                continue
            url_result += chunk + "&"
        return url_result

    # NOTE: is russify_attachment needed?
    # def russify_attachment(attachment_info: tuple[str, str]) -> tuple[str, str]:
    #     """Translate media type to Russian

    #     Args:
    #         attachment_info (tuple[str, str]): attachment's url and type

    #     Returns:
    #         tuple[str,str]: attachment with _maybe_ translated media type
    #     """
    #     # logger.info(f"{attachment_info = }")
    #     attachment_url, attachment_type = attachment_info
    #     # NOTE: attachment to russian mapping
    #     converting: dict[str, dict[str, str] | str] = dict(
    #         photo="фото",
    #         video="видео",
    #         graffiti="граффити",
    #         audio="аудио",
    #         audio_message="голосовое сообщение",
    #         doc="документ",
    #         link="ссылка",
    #         market="товар",
    #         market_album="подборка товаров",
    #         wall="запись на стене",
    #         wall_reply="комментарий на стене",
    #         sticker="стикер",
    #         gift="подарок",
    #         call=dict(
    #             video="видео-звонок",
    #             audio="звонок",
    #             canceled_by_initiator="завершён инициатором на этапе дозвона",
    #             canceled_by_receiver="завершён получателем на этапе дозвона",
    #             reached="состоялся и завершён любой стороной",
    #         ),
    #         poll="опрос",
    #     )
    #     item_name = attachment_type.split(" ")[0]
    #     russified_type = converting.get(item_name, item_name)

    #     if isinstance(russified_type, str):
    #         convert_dict = {"attachment_type": russified_type}
    #     else:
    #         convert_dict = russified_type

    #     russified_type = " ".join(
    #         x
    #         for i in attachment_type.split(" ")
    #         if (x := convert_dict.get(i, i))
    #     )

    #     return attachment_url, russified_type

    attachment_type: str = attachment.type
    media: dict[str, Any] = attachment.raw[attachment_type]

    owner_id: int | None = media.get("author_id", media.get("owner_id", None))

    async def get_from_url() -> attachment_func_return_type:
        return media.get("url")

    audio = get_from_url
    graffiti = get_from_url
    link = get_from_url

    async def default() -> attachment_func_return_type:
        return (
            media.get("url", f"vk.ru/{attachment_type}{owner_id}_{media['id']}"),
            f"""•Неизвестное вложение {attachment_type!r}•""",
        )

    async def photo() -> attachment_func_return_type:
        if "orig_photo" in media:
            return str(media["orig_photo"]["url"]), "фото"

        sizes = [
            photo_["url"]
            for photo_ in sorted(
                media.get("sizes", []),
                key=lambda x: x["height"],
                reverse=True,
            )
            if photo_["type"] in ["w", "z", "x"]
        ]
        if sizes:
            return sizes[0], "фото"
        return (
            f"https://vk.com/photo{media.get('owner_id', '???')}_{media.get('id', '???')}",
            "неизвестное фото",
        )

    async def video() -> attachment_func_return_type:
        player = media.get("player")
        if player:
            return player, f'видео "{media["title"]}"'

        return universal_

    async def doc() -> attachment_func_return_type:
        return (media["url"], f'Документ "{media["title"]}"')

    async def market() -> attachment_func_return_type:
        return media["market_url"], f'Товар "{media["title"]}"'

    async def market_album() -> attachment_func_return_type:
        return (
            "",
            f'Подборка товаров " {media["title"]}", id владельца: {media["owner_id"]}',
        )

    async def wall_reply() -> attachment_func_return_type:
        return (
            f"https://vk.com/wall{media['owner_id']}_{media['post_id']}?reply={media['id']}",
            f"Комментарий на стене №{media['id']} от пользователя №{media['owner_id']}",
        )

    async def sticker() -> attachment_func_return_type:
        return media["images"][-1]["url"], "Стикер"

    async def gift() -> attachment_func_return_type:
        return media["thumb_256"], "Подарок"

    async def audio_message() -> attachment_func_return_type:
        return media["link_mp3"], "Голосовое сообщение"

    async def wall() -> attachment_func_return_type:
        return f"https://vk.com/wall{media['from_id']}_{media['id']}", "Стена"

    async def call() -> attachment_func_return_type:
        call_type = "Видео-звонок" if media["video"] else "Звонок"
        suffix = {
            "canceled_by_initiator": "завершён инициатором на этапе дозвона",
            "canceled_by_receiver": "завершён получателем на этапе дозвона",
            "reached": "состоялся и завершён любой стороной",
        }[media["state"]]
        return "", f"{call_type} {suffix}" if suffix else call_type

    async def poll():
        r"""Format poll to this look:\n
        Анонимный опрос "Тест" от 12312312 - переголосовать нельзя, до 2000-01-01 00:00:00\n
        \\- Вариант 1\n
        \\- Вариант 2\n
        Проголосовало человек: 4.

        Публичный опрос "Тест"\n
        \\- Вариант 3\n
        \\- Вариант 4\n
        """
        # NOTE: options separated by " ⋅ " in VK

        poll_type: str = (
            "{type} опрос «{media[question]}» от {media[author_id]}".format(
                type="Анонимный" if media["anonymous"] else "Публичный",
                media=media,
            )
        )

        no_revote: str | None = (
            "переголосовать нельзя" if media["disable_unvote"] else None
        )
        time_limited: str | None = (
            f"до {datetime.datetime.fromtimestamp(media['end_date'])!s}"
            if media["end_date"]
            else None
        )

        additional_info: list[str | None] = [no_revote, time_limited]
        info: str = ", ".join([x for x in additional_info if x is not None])
        answer_numbers = media["votes"]

        answers = " - " + "\n - ".join(x["text"] for x in media["answers"])

        prefix = f"{poll_type} - {info}" if info else f"{poll_type}"

        suffix = f"Проголосовало человек: {answer_numbers}" if answer_numbers else ""

        # NOTE: господи боже мой, универсальная ссылка вида `vk.vru/{media_type}{media_author_id}_{media_id}`???
        link = f"vk.com/poll{media['author_id']}_{media['id']}"

        return link, f"{prefix}\n{answers}\n{suffix}".strip()

    # NOTE: attachment to text mapping
    translate_dict: dict[str, Callable[[], Awaitable[attachment_func_return_type]]] = {}
    """Значение словаря (ссылка-на-медиа, тип-медиа) | ссылка-на-медиа"""
    translate_dict.update(
        {
            "photo": photo,
            "video": video,
            "audio": audio,
            "doc": doc,
            "market": market,
            "market_album": market_album,
            "wall_reply": wall_reply,
            "sticker": sticker,
            "gift": gift,
            "audio_message": audio_message,
            "wall": wall,
            "graffiti": graffiti,
            "link": link,
            "call": call,
            "poll": poll,
        },
    )
    aliases: dict[str, Callable[[], Awaitable[attachment_func_return_type]]] = {
        "audio-message": audio_message,
        "gift-item": gift,
    }
    translate_dict.update(aliases)

    try:
        callback = translate_dict.get(attachment_type, default)
        result: str | tuple[str, str] = await callback()
    except KeyError:
        result = (universal_url, f"""•Неизвестное вложение {attachment_type!r}•""")
        logger.exception("Didn't get item")
        # {ex.args[0]}. {attachment=}, {media=}")

    if isinstance(result, str):
        url = clean_url(result)
        to_return = (url, attachment_type)

    elif isinstance(result, tuple):  # pyright: ignore[reportUnnecessaryIsInstance]
        url, attachment_type = result
        if url is None:
            url = universal_url
        else:
            url: str = clean_url(url)
        to_return = (url, attachment_type)
    elif result is None:
        to_return = universal_url, attachment_type
    else:
        msg = f"Unknown type {type(result)}!"
        raise TypeError(msg)

    # NOTE: is russify_attachment needed?
    # to_return = russify_attachment(to_return)
    return to_return


SEP = "\n * "


async def parse_message(message: Message, api: VKApi, text_depth: int) -> str:
    """Returns 4 options:
    ```python
        option_1 = f"[some time] [ЛС] [Dialog Title / Sender Name] (ID:123): some text"
        option_2 = f"[some time] [Dialog Title / Sender Name] (ID:123): some text"
        option_3 = f"[some time] [ЛС] [Dialog Title / Sender Name]: some text"
        option_4 = f"[some time] [Dialog Title / Sender Name]: some text"
        ```.
    """
    text = html.unescape(message.text) or "*нет текста*"

    to_add: list[str] = []
    action: None | MessageAction = getattr(message, "action", None)
    if action:
        action_str = await action_to_string(action, api)
        to_add.append(action_str)
        del action, action_str

    if text_depth:
        await check_attached_messages(message, to_add, api, text_depth)
    to_add.extend(await check_attachments(message))

    if text_depth:
        msg_url = get_message_url(message)
        to_add.append(f'<a href="{msg_url}">сообщение</a>')
    to_add_string = SEP.join(["", *to_add]) if to_add else ""

    time = f"{message.date:%d.%m.%y, %H:%M:%S}" or "Unknown time"
    string = await get_dialog_string(message, api)
    msg_text = text + to_add_string

    return f"[{time}] {string}: {msg_text}"


async def check_attachments(
    message: Message | ForwardMessage | ReplyMessage,
    to_add: list[str] | None = None,
) -> list[str]:
    """Return something like ["&lt;a href="url">something&lt;/a>", "&lt;a href="url">something2&lt;/a>"]."""
    attachments = message.attachments
    to_add = to_add or []
    tmp_list: list[str] = []
    for attachment in attachments:
        url, type_str = await get_attachment_info(attachment)
        tmp_list.append(f'<a href="{url}">{type_str}</a>' if url else type_str)
        # if url:
        #     tmp_list.append(f'!test! <a href="{url}">{type_str}</a>')
        # tmp_list.append(f"{type_str}: {url}" if url else type_str)

    to_add.extend(tmp_list)
    return tmp_list


async def parse_forwarded_messages(
    api: VKApi, forwarded_messages: list[ForwardMessage], text_depth: int = 3,
) -> str:
    cache = CacheMethods(api)
    fwd_list: list[str] = []
    for fwd in forwarded_messages:
        tmp_list_: list[str] = []
        attachments = await check_attachments(fwd, tmp_list_)
        if (rtm := fwd.reply_message) and text_depth:
            rtm_str = await parse_replied_message(api, rtm, text_depth=text_depth)
            attachments.append(
                "С ответом на сообщение:<blockquote expandable>"
                + rtm_str.replace(SEP, "\n | ")
                + "</blockquote>",
            )
        elif rtm:
            attachments.append(f'<a href="{rtm.link}">Сообщение</a>')

        if (fwd_msgs := fwd.forwarded_messages) and text_depth:
            fwd_str = await parse_forwarded_messages(
                api, fwd_msgs, text_depth=text_depth - 1,
            )
            attachments.append(
                "С пересланными сообщениями:<blockquote expandable>"
                + fwd_str.replace(SEP, "\n | ")
                + "</blockquote>",
            )

        elif fwd_msgs:
            attachments.append("С пересланными сообщениями...")

        attachments_str = SEP.join(attachments)
        user = await cache.get_user(fwd.from_id)

        fwd_list.append(f"{user}: {fwd.text}\n{attachments_str}")

    return SEP.join([("\n" + fwd_).replace("\n", SEP) for fwd_ in fwd_list])


async def parse_replied_message(
    api: VKApi,
    reply_to_message: ReplyMessage,
    text_depth: bool | int = False,
) -> str:
    cache = CacheMethods(api)
    reply_message_normal = Message.model_validate(
        await cache.get_message(reply_to_message.id),
    )
    rtm = await parse_message(
        reply_message_normal,
        api,
        text_depth=(0 if text_depth >= 0 else text_depth - 1),
    )
    return ("\n" + rtm).replace("\n", SEP)


async def check_attached_messages(
    message: Message, to_add: list[str], api: VKApi, text_depth: int,
) -> None:
    if text_depth == 0:
        return

    if reply_to_message := message.reply_message:
        rtm_str = await parse_replied_message(
            api,
            reply_to_message,
            text_depth=(1 if text_depth >= 0 else text_depth - 1),
        )
        rtm_string = (
            f"С ответом на сообщение:<blockquote expandable>{rtm_str}</blockquote>"
        )
        to_add.append(rtm_string)

    if forwarded_messages := message.forwarded_messages:
        fwd_string = await parse_forwarded_messages(
            api, forwarded_messages, text_depth=text_depth - 1,
        )
        forwarded_string = f"С пересланными сообщениями: <blockquote expandable>{fwd_string}</blockquote>"
        to_add.append(forwarded_string)


async def parse_event(
    event: Event,
    api: VKApi,
    text_depth: int = -1,
) -> tuple[str, bool]:
    """Return output and chat_is_in_blocklist."""
    cache = CacheMethods(api)
    msg = await cache.get_message(event.message_id)
    message = Message.model_validate(msg)
    text = await parse_message(message, api, text_depth)
    conversation = await cache.get_dialog(message.peer_id)
    is_in_blocklist = conversation in CHATS_BLACKLIST
    return text, is_in_blocklist


# type PHOTO_TYPES = str | bytes | pathlib.Path | io.BytesIO
# PHOTO_MAX_LEN = 1

# @overload
# async def upload_photos(api: VkApiMethod, peer_id: int, photos: list[PHOTO_TYPES]) -> list[Photo]: ...
# @overload
# async def upload_photos(api: VkApiMethod, peer_id: int, photos: PHOTO_TYPES) -> Photo: ...
# async def upload_photos(
#     api: VkApiMethod, peer_id: int, photos: PHOTO_TYPES | list[PHOTO_TYPES]
# ) -> Photo | list[Photo]:
#     # TODO: use single upload server
#     photos = photos if isinstance(photos, list) else [photos]

#     if len(photos) > PHOTO_MAX_LEN:
#         # len(photo) = 13, 13 // 5 = 2
#         result: list[Photo] = []
#         for i in range(0, len(photos) // PHOTO_MAX_LEN):
#             tmp = photos[PHOTO_MAX_LEN * i : PHOTO_MAX_LEN * (i + 1)]
#             tmp_res = await upload_photos(api, peer_id, tmp)
#             result.extend(tmp_res)
#         return result

#     files: list[io.BytesIO] = []
#     for photo in photos:
#         if isinstance(photo, str):
#             raw = pathlib.Path(photo).read_bytes()
#         elif isinstance(photo, bytes):
#             raw = photo
#         elif isinstance(photo, pathlib.Path):
#             raw = photo.read_bytes()
#         elif isinstance(photo, io.BytesIO):
#             raw = bytes(photo.getbuffer())
#         else:
#             raise TypeError(f"Unknown type {type(photo)}!")
#         fake_file = io.BytesIO(raw)
#         files.append(fake_file)

#     to_upload = {"photo":files[0]}
#     # to_upload: dict[str, io.BytesIO] = {
#     #     f"file{x}": y for (x, y) in zip(range(PHOTO_MAX_LEN), files)
#     # }

#     upload_server_info = GetMessagesUploadServer(**(await api.photos.getMessagesUploadServer(peer_id=peer_id)))

#     upload_answer = UploadServerAnswer(
#         **(
#             await api._vk.http.post(
#                 upload_server_info.upload_url, files=to_upload
#             )
#         ).json()
#     )

#     result = await api.photos.saveMessagesPhoto(
#         photo=upload_answer.photos_list,
#         server=
#     )
#     # upload_answer.


#     return Photo(**{})


__all__ = ["add_pair", "get_tg_id", "get_vk_id"]
logger = getLogger(__name__)


URL_RE = re.compile(
    r"https?:\/\/(?:www\.)?"
    r"[-a-zA-Z0-9@:%._\+~#=]{2,256}\.[a-z]{2,4}\b"
    r"(?:[-a-zA-Z0-9@:%_\+.~#?&//=]*)",
)


def beautify_print(
    obj: Event | Any, indent: int | None = 4, need_to_print: bool = True,
) -> str:
    string = json.dumps(
        obj,
        indent=indent,
        ensure_ascii=False,
        sort_keys=True,
        default=lambda x: (
            {i: getattr(x, i) for i in dir(x) if i[0] != "_"}
            if isinstance(x, Event)
            else repr(x)
        ),
    )
    if need_to_print:
        logger.debug("printing...", object=obj)
    return string


def get_pair_for_dict(event: Event) -> tuple[int, int] | None:
    """Make key for dict from Event's peer_id + message_id or returns None if both of them not found.

    Args:
        event (Event): event which contains peer+message ids

    Returns:
        tuple[int, int] | None: Result key

    """
    peer_id: int | None = getattr(event, "peer_id", None)
    msg_id: int | None = getattr(event, "message_id", None)
    if peer_id and msg_id:
        return (peer_id, msg_id)
    return None


# def get_reactions(
#     api: vk_api.vk_api.VkApiMethod,
# ) -> dict[int, str]:
#     result = api.messages.getReactionsAssets()
#     # logger.debug(result)
#     assets = result["assets"]
#     reactions = {emoji["reaction_id"]: emoji["links"]["static"] for emoji in assets}
#     # exit()
#     return reactions


# def get_reaction(api: vk_api.vk_api.VkApiMethod, reaction_id: int, default="") -> str:
#     """returns url to reaction"""
#     reactions = get_reactions(api)
#     return reactions.get(reaction_id, default)


def get_message_url(thing: Event | Message) -> str:
    # logger.debug(f"{thing=}")
    peer_id = thing.peer_id
    if isinstance(thing, Message):
        msg_id = thing.conversation_message_id
    elif isinstance(thing, Event):  # pyright: ignore[reportUnnecessaryIsInstance]
        msg_id = thing.message_id
    else:
        msg = f"I dont know about {type(thing)}!"
        raise TypeError(msg)
    # return f"https://vk.com/im/convo/{peer_id}?cmid={msg_id}"
    return f"https://web.vk.me/convo/{peer_id}?cmid={msg_id}"


def find_first_message_media_url_index(text: str) -> int:
    links = URL_RE.findall(text)
    url = find_first_message_media_url(text)
    if not url:
        logger.debug("not found url...", links=links, url=url)
        return 0
        # logger.debug("not found url...", links=links, url=url)
    logger.debug("trying to links.index", links=links, url=url)
    return links.index(url)


def find_first_message_media_url(text: str) -> str:
    """For example
    ```[Time2] [Chat1 / User2]: text
    * With reply to message:<blockquote expandable>
    * [Time1] [Chat1 / User1]: *no text*
    *  * <a href="https://sun0-00.userapi.com/photo1">photo1</a>
    *  * <a href=""https://vk.com/doc1">document1</a>
    *  * <a href="https://web.vk.me/convo/CHAT_ID?cmid=CONVERSATION_MESSAGE_ID1">message</a></blockquote>
    * <a href="https://sun0-00.userapi.com/photo2">photo2</a>
    * <a href="https://web.vk.me/convo/CHAT_ID?cmid=CONVERSATION_MESSAGE_ID2">message</a>
    ```
    it's should be url to `photo2`.
    """
    links_in_msg = "\n".join(
        x for x in text.splitlines() if x.strip().startswith("* <a")
    )

    links = URL_RE.findall(links_in_msg)
    logger.debug("trying to links[0]", links=links)
    return links[0] if links else ""


logger = getLogger(__name__)

nl = "\n"
