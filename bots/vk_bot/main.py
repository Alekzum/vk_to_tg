import asyncio
import html
import traceback

import vk_api
from httpx import NetworkError, RemoteProtocolError, TimeoutException
from requests.exceptions import ConnectionError, Timeout
from structlog import getLogger
from vk_api.longpoll import Event, VkEventType

from utils.config import OWNER_ID
from utils.interface.user_settings import UserSettingsManager
from utils.longpoll import (
    get_client_and_longpoll,
    get_last_vk_id,
    load_longpoll_info,
    save_longpoll_info,
)
from utils.vk_api import VKApi
from utils.vk_api.raw import AsyncVkLongPoll

from ..interface import MyTelegram
from ..tg_utils import send_to_tg
from ..vk_utils import beautify_print
from . import handlers

logger = getLogger(__name__)
TIMEOUT_EXCEPTIONS = (
    Timeout,
    ConnectionError,
    NetworkError,
    TimeoutException,
    RemoteProtocolError,
)


cache: dict[str, dict[tuple, dict]] = {
    "profiles_list_to_dict": {},
    "groups_list_to_dict": {},
    "conversations_list_to_dict": {},
}


def log(text: str) -> None:
    # """like logger.info, but doesn't log via logger :clueless:"""
    logger.debug(f"{text}")


def profiles_list_to_dict(src: list[dict]) -> dict[int, dict]:
    cache_: dict = cache["profiles_list_to_dict"]
    key = tuple([repr(item) for item in src])
    return cache_.get(
        key, cache_.setdefault(key, {profile["id"]: profile for profile in src}),
    )


def groups_list_to_dict(src: list[dict]) -> dict[int, dict]:
    cache_: dict = cache["groups_list_to_dict"]
    key = tuple([repr(item) for item in src])
    return cache_.get(
        key, cache_.setdefault(key, {group["id"]: group for group in src}),
    )


def conversations_list_to_dict(src: list[dict]) -> dict[int, dict]:
    cache_: dict = cache["conversations_list_to_dict"]
    key = tuple([repr(item) for item in src])
    return cache_.get(
        key, cache_.setdefault(key, {chat["peer"]["id"]: chat for chat in src}),
    )


async def handle_(event: Event, api: VKApi, tg_client: MyTelegram) -> bool:
    """Uh...

    Args:
        event (Event): just event
        api (AsyncVkApi): user's API
        tg_client (telegram_bot.classes.MyTelegram): user's tg client

    Returns:
        bool: Is chat in blacklist

    """

    def print_if_its_me(obj):
        return beautify_print(obj) if tg_client.chat_id == OWNER_ID else None

    if event.type in {601, 602}:
        return False

    await tg_client.config.load_values()

    peer_id: int | None = getattr(event, "peer_id", None)
    if peer_id:
        if peer_id in tg_client.config.blacklist:
            return False
        # logger.debug("peed id is not in blacklist", peer_id=peer_id)
        peer_name = handlers.chats_cache.get(peer_id, await api.get_dialog(peer_id))
        if peer_name is not None:
            handlers.chats_cache[peer_id] = peer_name
            if peer_name in tg_client.config.blacklist:
                return False
            # logger.debug("peer name is not in blacklist", peer_name=peer_name)

    # peer_id = getattr(event, "chat_id", None)
    # chat_id: int
    if chat_id := getattr(event, "chat_id", None):
        chat_id = round(chat_id + 2e9)
        if chat_id in tg_client.config.blacklist:
            return False

        chat = await api.get_dialog(chat_id) if chat_id else None
        if chat in tg_client.config.blacklist:
            return False

    logger.debug(
        "Handling new event",
        event_object=event,
        event_type=event.type,
        **{"event.__dict__": event.__dict__},
    )
    if event.type == VkEventType.MESSAGE_NEW:
        print_if_its_me(event)
        await handlers.on_new_message(event, api, tg_client)

    elif event.type == VkEventType.USER_TYPING:
        await handlers.on_user_typing(event, api, tg_client)

    elif event.type == VkEventType.USER_TYPING_IN_CHAT:
        await handlers.on_user_typing_in_chat(event, api, tg_client)

    elif event.type == VkEventType.MESSAGE_EDIT:
        print_if_its_me(event)
        await handlers.on_edit_message(event, api, tg_client)

    elif event.type == VkEventType.READ_ALL_OUTGOING_MESSAGES:
        await handlers.on_real_all_outgoing_messages(event, api, tg_client)

    elif event.type == VkEventType.READ_ALL_INCOMING_MESSAGES:
        print_if_its_me(event)
        await handlers.on_read_all_incoming_messages(event, api, tg_client)

    elif event.type == VkEventType.MESSAGES_COUNTER_UPDATE:
        # event = MessagesCounterUpdate
        await handlers.on_unread_messages_counter_update(event, api, tg_client)

    elif event.type in {
        VkEventType.MESSAGE_FLAGS_RESET,
        VkEventType.MESSAGE_FLAGS_REPLACE,
        VkEventType.MESSAGE_FLAGS_SET,
    }:
        await handlers.on_message_flag_interacted(event, api, tg_client)

    else:
        print_if_its_me(event)
        await handlers.on_other_event(event, api, tg_client)
    print()
    return True


async def get_old_messages(
    api: VKApi,
    vk_longpoll: AsyncVkLongPoll,
    tg_client: MyTelegram,
) -> None:
    logger = getLogger(__name__ + ".get_old_messages")
    user_id = tg_client.chat_id
    max_msg_id = await get_last_vk_id(user_id)
    result: dict = {"more": 1}
    index = 0
    while result.get("more"):
        temp_index = index
        result = await api.api.get_api().messages.getLongPollHistory(
            ts=vk_longpoll.ts,
            pts=vk_longpoll.pts,
            lp_version=3,
            credentials=True,
            max_msg_id=max_msg_id,
        )
        logger.debug("got history details", longpoll_details=result)
        server = result["credentials"]["server"]
        ts = result["credentials"]["ts"]
        key = result["credentials"]["key"]
        pts = result["new_pts"]

        history: list[list] = iter(result["history"].copy())

        event: list[int]
        for event in history:
            if event[0] in {4, 5}:
                try:
                    msg = await api.get_message(event[1])
                except ValueError:
                    await save_longpoll_info(user_id, ts, pts, log=False)
                    continue
                if msg is None:
                    logger.debug("not found message - deleted")
                    await save_longpoll_info(user_id, ts, pts, log=False)
                    continue
                logger.debug("providing updated event", event_object=event)
                to_new_event = event + [msg.date.timestamp(), msg.text]
                built_event = Event(to_new_event)
            else:
                logger.debug("providing unchanged event", event_object=event)
                built_event = Event(event)

            need_to_log = await handle(built_event, api, tg_client)
            vk_longpoll.ts = ts
            vk_longpoll.pts = pts
            await save_longpoll_info(user_id, ts, pts, log=False)
            if need_to_log:
                index += 1
                logger.debug(
                    "ts+pts",
                    ts=vk_longpoll.ts,
                    pts=vk_longpoll.pts,
                    user_id=user_id,
                    index=index,
                )
                await asyncio.sleep(0)
            if tg_client.chat_id == OWNER_ID:
                logger.debug(
                    "getLongPollHistory at OWNER",
                    built_event=built_event,
                    event_object=event,
                )
            await asyncio.sleep(0)

        if index:
            logger.debug(
                "Processed batch of updates",
                user_id=user_id,
                count_total=index,
                count_batch=index - temp_index,
            )
            await save_longpoll_info(
                user_id, vk_longpoll.ts, vk_longpoll.pts, log=False,
            )
            if user_id == OWNER_ID:
                logger.info(
                    "ts+pts",
                    ts=vk_longpoll.ts,
                    pts=vk_longpoll.pts,
                    user_id=user_id,
                )

        vk_longpoll.server = server
        vk_longpoll.ts = ts
        vk_longpoll.key = key
        vk_longpoll.pts = pts
        await save_longpoll_info(
            tg_client.chat_id, vk_longpoll.ts, vk_longpoll.pts, log=True,
        )


async def handle(event: Event, api: VKApi, tg_client: MyTelegram, _retries=5) -> bool:
    """Uh... handle event and except ApiError

    Args:
        event (Event): just event
        api (AsyncVkApi): user's API
        tg_client (telegram_bot.classes.MyTelegram): user's tg client

    Returns:
        bool: Is chat in blacklist

    """

    async def handle_exception(ex: Exception):
        error_str = "".join(traceback.format_exception(ex))

        logger.error(error_str)
        logger.debug(error_str)
        await send_to_tg(
            tg_client, error_str + "\n" + html.escape(f"Событие: {event!r}"),
        )
        # logger.error(error_str)

    try:
        return await handle_(event, api, tg_client)
    except vk_api.exceptions.ApiError as ex:
        if _retries > 0:
            await asyncio.sleep(1)
            return await handle(event, api, tg_client, _retries=_retries - 1)
        await handle_exception(ex)
        return False

    # except Exception as ex:
    #     await handle_exception(ex)
    #     return False


async def main(user_id: int):
    temp_logger = getLogger(__name__, user_id=user_id)
    temp_logger.debug("Получение вк клиента и longpoll'а...")

    tg_client = MyTelegram(user_id, "VkAPI2TgBot")
    temp_logger.debug("ТГ бот стартует...")
    await tg_client.init()

    # vk_client = await get_vk_api(user_id)
    retries = 10
    while True:
        try:
            vk, vk_longpoll = await get_client_and_longpoll(user_id)
        except TIMEOUT_EXCEPTIONS:
            if retries <= 0:
                await tg_client.send_text(
                    "Не удалось начать получение сообщений из-за таймаута",
                )
                raise
            retries -= 1
            temp_logger.debug("timeout, retrying", retries=retries)
            continue
        except ValueError as ex:
            await tg_client.send_text(
                f"Не удалось начать получение сообщений из-за ошибки: {html.escape(str(ex))}",
            )
            raise
        else:
            break

    ts, pts = await load_longpoll_info(
        user_id, default_ts=vk_longpoll.ts, default_pts=vk_longpoll.pts,
    )
    temp_logger.info("Saved", ts=ts, pts=pts)
    await vk_longpoll.update_longpoll_server(update_pts=False)
    vk_longpoll.ts, vk_longpoll.pts = ts, pts

    await vk_longpoll.update_longpoll_server(update_pts=True)
    assert vk_longpoll.ts is not None, f"vk_longpoll.ts is None for {user_id=}"
    assert vk_longpoll.pts is not None, f"vk_longpoll.pts is None for {user_id=}"
    server_ts, server_pts = vk_longpoll.ts, vk_longpoll.pts
    temp_logger.info("On server", ts=server_ts, pts=server_pts)

    ts, pts = await load_longpoll_info(
        user_id, default_ts=vk_longpoll.ts, default_pts=vk_longpoll.pts,
    )
    if ts == 0:
        temp_logger.info("ts unknown, using from server")
        ts = server_ts
    if pts == 0:
        temp_logger.info("pts unknown, using from server")
        pts = server_pts
    temp_logger.info("Saved", ts=ts, pts=pts)
    await vk_longpoll.update_longpoll_server(update_pts=False)
    vk_longpoll.ts, vk_longpoll.pts = ts, pts
    assert ts is not None, f"ts is None for {user_id=}"
    assert pts is not None, f"pts is None for {user_id=}"

    temp_logger.info(f"Bot is getting last {server_pts - pts} events")
    await get_old_messages(vk, vk_longpoll, tg_client)

    server_ts, server_pts = vk_longpoll.ts, vk_longpoll.pts
    user_settings = UserSettingsManager(user_id)
    polling_state = user_settings.polling_state
    await polling_state.set(True)
    await tg_client.send_text("Бот запущен!")
    temp_logger.info("bot is started")

    while await polling_state.get():
        try:
            index = 0
            events = await vk_longpoll.check()
            for event in events:
                need_to_log = await handle(event, vk, tg_client)
                await save_longpoll_info(
                    user_id, vk_longpoll.ts, vk_longpoll.pts, log=False,
                )
                if need_to_log:
                    index += 1
                    temp_logger.debug(
                        "ts+pts",
                        ts=vk_longpoll.ts,
                        pts=vk_longpoll.pts,
                        index=index,
                    )

                await asyncio.sleep(0)
            # await save_longpoll_info(
            #     user_id, vk_longpoll.ts, vk_longpoll.pts, log=False
            # )
            if index:
                temp_logger.debug(f"Processed {index} updates")
                if user_id == OWNER_ID:
                    temp_logger.info(
                        "ts+pts",
                        ts=vk_longpoll.ts,
                        pts=vk_longpoll.pts,
                    )

        except KeyboardInterrupt:
            temp_logger.info("set polling state to False")
            await polling_state.set(False)

        except TIMEOUT_EXCEPTIONS as ex:
            temp_logger.warning("timeout")
            temp_logger.debug(f"timeout, {ex=}")
            await asyncio.sleep(10)

        except Exception as ex:
            trace = traceback.format_exc()

            public_trace = f"Возникла ошибка. {ex}"
            private_trace = f"{user_id=}, traceback: {trace}"

            temp_logger.warning("Exception!", ex=ex)
            print(private_trace)
            temp_logger.debug(private_trace, exc_info=True)
            await tg_client.send_text(public_trace)
            await send_to_tg(tg_client, text=private_trace, chat_id=OWNER_ID)
            await asyncio.sleep(5)

        try:
            await asyncio.sleep(0)
        except asyncio.CancelledError:
            break

    await tg_client.stop()

    await save_longpoll_info(user_id, vk_longpoll.ts, vk_longpoll.pts, log=True)
    temp_logger.info("saved longpoll info", ts=vk_longpoll.ts, pts=vk_longpoll.pts)
