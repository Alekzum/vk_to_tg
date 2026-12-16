import operator
import re
from html import escape
from inspect import iscoroutinefunction
from typing import Any, cast

import vk_api
from aiogram import Bot, F, Router, types
from aiogram.utils import formatting
from aiogram_dialog import Dialog, DialogManager, StartMode, Window
from aiogram_dialog.api.entities import MarkupVariant
from aiogram_dialog.widgets import (
    input as w_input,
)
from aiogram_dialog.widgets import (
    kbd as w_kbd,
)
from aiogram_dialog.widgets import (
    text as w_text,
)
from structlog import getLogger

from bots.telegram_bot.utils import (
    load_user_from_data,
    retry_coroutine,
    save_user_to_data,
    save_user_to_data_on_click,
)
from bots.telegram_bot.utils.fsm_states import TGSettingStates
from utils.config import Config
from utils.interface.user_settings import UserSettingsManager
from utils.vk_api import AsyncVkApi, VKApi, get_vk_api
from utils.vk_api.classes.get_conversations import GetConversations

from .handler_vk_send import (
    CHATS_PAGE_LEN,
    on_page_changed,
)


# region blacklist
class BlacklistThings:
    @staticmethod
    async def chats_getter(dialog_manager: DialogManager, **data):
        bot: Bot = data["bot"]
        user = await load_user_from_data(dialog_manager=dialog_manager)

        logger.debug("get user's blacklist", user_id=user.id)
        cfg = await Config(user.id).load_values()
        vk = await get_vk_api(user.id)

        results: list[str] = []
        failed: list[tuple[int, Exception]] = []

        chat_name: str
        for chat in cfg.blacklist:
            if isinstance(chat, str):
                results.append(chat)
                continue
            try:
                # get chat name from this ID
                chat_name = await vk.get_dialog(chat)
            except Exception as ex:
                logger.warning(
                    "Didn't got dialog name",
                    exc_info=True,
                )
                failed.append((chat, ex))

                # use this ID as chat's name
                chat_name = str(chat)
                # results.append(str(chat))
                # continue

            chat_with_links = (
                f"{escape(str(chat_name))} (links: "
                f'<a href="https://vk.com/im/convo/{escape(str(chat))}">vk.com</a>, '
                f'<a href="https://web.vk.me/convo/{escape(str(chat))}">web.vk.me</a>'
                ")"
            )
            results.append(chat_with_links)

        if failed:
            failed_string = "\n - ".join(
                ["Не удалось получить названия этих чатов:"]
                + [
                    f"{escape(str(chat_id))}: Из-за ошибки «{escape(str(ex))}»"
                    for (chat_id, ex) in failed
                ],
            )

            await bot.send_message(user.id, failed_string)
        blacklist = (
            "\n - ".join([""] + [str(i) for i in results])
            if results
            else "*Чёрный список пуст*"
        )

        return {"chats_blacklist": blacklist}

    @staticmethod
    async def on_selected_blacklist(dialog_manager: DialogManager, **_):
        user = await load_user_from_data(dialog_manager=dialog_manager)

        logger.debug("get user's selected blacklist", user_id=user.id)
        cfg = await Config.load_user_values(user.id)
        peer_ids = cfg.blacklist
        blacklist = (
            "\n - ".join([""] + [str(i) for i in peer_ids])
            if peer_ids
            else "*Чёрный список пуст*"
        )
        return {"chats_blacklist": blacklist}

    @staticmethod
    async def save_blacklist(
        event: types.CallbackQuery,
        widget: w_kbd.Button,
        dialog_manager: DialogManager,
        # selected_id: int,
    ) -> None:
        await save_user_to_data_on_click(
            callback_query=event,
            widget=widget,
            dialog_manager=dialog_manager,
        )
        user = await load_user_from_data(dialog_manager=dialog_manager)

        user_id = user.id
        logger.debug("saving blacklist for user", user_id=user_id)

        peer_ids = dialog_manager.dialog_data.get("vk_blacklist_peer_ids", [])

        await UserSettingsManager(user_id).blacklist.set(peer_ids)

    @staticmethod
    async def on_check_blacklist_click(
        event: types.CallbackQuery,
        select: w_kbd.ManagedMultiselect[int],
        dialog_manager: DialogManager,
        _: int,
    ) -> None:
        user: types.User = event.from_user
        dialog_manager.dialog_data["user"] = user

        user_id = user.id
        logger.debug("selected ids for user", user_id=user_id)

        chats_data: list[tuple[int, str, int]] = dialog_manager.dialog_data[
            "vk_chat_list_data"
        ]
        chats_data = list(chats_data)
        item_ids = select.get_checked()

        peer_ids = []
        for item in chats_data:
            if item[0] in item_ids:
                peer_ids.extend([item[1], item[2]])

        logger.debug(
            "new blacklist for user",
            selected_item_ids=item_ids,
            peer_ids=peer_ids,
            user_id=user_id,
        )
        dialog_manager.dialog_data["vk_blacklist_peer_ids"] = peer_ids

    @staticmethod
    async def parse_chats(
        api: VKApi,
        raw_chats: GetConversations,
        offset: int,
        count: int = CHATS_PAGE_LEN,
    ) -> list[tuple[int, str, int]]:
        """List of (chat_index, chat_name, chat_peer_id)."""
        # we get only CHATS_PAGE_LEN chat with offset current_page*CHATS_PAGE_LEN
        raw_peers = [
            chat.conversation.peer.id for chat in raw_chats.response.items
        ]
        peers_to_find: list[tuple[str, int]] = []
        for peer_id in raw_peers:
            pair = (await api.get_peer(peer_id), peer_id)
            if not isinstance(pair[0], str):
                msg = "Peer's name is not string"
                raise TypeError(msg, type(pair[0]))
            if not isinstance(pair[1], int):
                msg = "Peer's ID is not string"
                raise TypeError(msg, type(pair[1]))
            peers_to_find.append(pair)

        peers: list[tuple[str, int]] = (
            []
            + [("_", -0)] * offset
            + peers_to_find
            + [("_", -0)] * (raw_chats.response.count - (offset + count))
        )
        # [:offset], [offset:offset+count], [offset+count:]
        #  offset     count                  items-(offset+count)

        chats_list: list[tuple[int, str, int]] = [
            (index, item[0], item[1]) for (index, item) in enumerate(peers)
        ]

        return chats_list

    @staticmethod
    async def check_blacklist_access(
        cb: types.CallbackQuery,
        _: w_kbd.Button,
        dialog_manager: DialogManager,
    ) -> None:
        """{"chats": (chat_index, chat_name, chat_peer_id)}."""
        user: types.User = cb.from_user
        dialog_manager.dialog_data["user"] = user

        offset = dialog_manager.dialog_data.get("vk_chat_list_offset", 0)
        raw_chats_: dict = dialog_manager.dialog_data.get(
            "vk_chat_conversations",
            {},
        )

        dialog_manager.dialog_data["vk_chat_conversations"] = raw_chats_
        raw_chats = raw_chats_.get(offset)

        user_id = user.id
        api = await get_vk_api(user_id)

        if not raw_chats:
            logger.debug("get chats", user_id=user_id)
            try:
                response = await api.api.get_api().messages.getConversations(
                    offset=offset,
                    count=CHATS_PAGE_LEN,
                )
            except vk_api.ApiError as ex:
                logger.warning(
                    "Didn't got chats bc exception",
                    user_id=user_id,
                    exc_info=True,
                )

                answer = dialog_manager.event.answer
                if iscoroutinefunction(answer):
                    await answer(f"Failed! {ex}")
                await dialog_manager.answer_callback()

                return
            raw_chats = GetConversations(response=response)
            dialog_manager.dialog_data["vk_chat_conversations"][offset] = (
                raw_chats.model_dump()
            )

        dialog_manager.dialog_data["vk_chat_list_offset"] = offset

        chats_list = await BlacklistThings.parse_chats(api, raw_chats, offset)

        dialog_manager.dialog_data["vk_chat_list_data"] = chats_list
        logger.debug(
            "return chats",
            user_id=user_id,
            chats_list_len=len(chats_list),
            offset=offset,
            count=CHATS_PAGE_LEN,
        )
        await dialog_manager.start(
            TGSettingStates.Blacklist.SELECT,
            data={"chats": chats_list},
        )

    dialog = Dialog(
        Window(
            w_text.Const(
                "Выбирайте чаты, которые хотите добавить в чёрный список",
            ),
            w_kbd.ScrollingGroup(
                w_kbd.Multiselect(
                    checked_text=w_text.Format("• {item[1]}"),
                    unchecked_text=w_text.Format("{item[1]}"),
                    id="vk_blacklist_chats_item",
                    item_id_getter=operator.itemgetter(0),
                    items="chats",
                    type_factory=int,
                    on_click=on_check_blacklist_click,
                    # on_click=check_blacklist
                ),
                id="vk_blacklist_chats",
                width=1,
                height=CHATS_PAGE_LEN,
                on_page_changed=on_page_changed,
            ),
            w_kbd.Next(
                w_text.Const("Сохранить"),
                on_click=save_user_to_data_on_click,
            ),
            w_kbd.Cancel(
                w_text.Const("Отмена"),
                on_click=save_user_to_data_on_click,
            ),
            getter=chats_getter,
            state=TGSettingStates.Blacklist.SELECT,
            preview_add_transitions=[
                w_kbd.SwitchTo(
                    text=w_text.Const(""),
                    id="back2settings",
                    state=TGSettingStates.MENU,
                ),
            ],
        ),
        Window(
            w_text.Format(
                "Ваш выбор чатов: {chats_blacklist}. Хотите сохранить чёрный список?",
            ),
            w_kbd.Cancel(w_text.Const("Да"), on_click=save_blacklist),
            w_kbd.Back(
                w_text.Const("Нет"),
                on_click=save_user_to_data_on_click,
            ),
            state=TGSettingStates.Blacklist.CONFIRM,
            getter=on_selected_blacklist,
            preview_add_transitions=[
                w_kbd.SwitchTo(
                    text=w_text.Const(""),
                    id="back2settings",
                    state=TGSettingStates.MENU,
                ),
            ],
        ),
    )


# region api key
class AccessTokenThings:
    VK_KEY_NAME = "vk_new_access_token"
    re_access_token = re.compile(r"^vk1\.a\.[A-Za-z0-9\-\_]+$")

    @staticmethod
    def str_access_token(raw_value: Any) -> Any:
        value = str(raw_value)
        if AccessTokenThings.re_access_token.fullmatch(value) is None:
            msg = "Value didn't matched access token's regular expression"
            raise ValueError(
                msg,
                AccessTokenThings.re_access_token,
                value,
            )
        return value

    @staticmethod
    async def on_write_token(dialog_manager: DialogManager, **data):
        logger.debug("Getting user's ID")
        event = dialog_manager.event
        unknown_data = "Неизвестно"

        bot: Bot = dialog_manager.middleware_data["bot"]
        dict2return = {
            AccessTokenThings.VK_KEY_NAME: unknown_data,
            "current_bot_name": (await bot.me()).username,
        }

        if isinstance(event, types.ErrorEvent):
            logger.warning("Got error event", event_caused=dialog_manager.event)
            return dict2return

        user = await load_user_from_data(dialog_manager=dialog_manager)
        user_id = user.id
        logger.debug("Getting token", user_id=user_id)

        data = await UserSettingsManager(user_id).token.get()
        if data is None:
            logger.warning(
                "Got unknown token",
                event_caused=dialog_manager.event,
                user_id=user_id,
            )
            data = unknown_data
        dialog_manager.dialog_data[AccessTokenThings.VK_KEY_NAME] = data
        dict2return[AccessTokenThings.VK_KEY_NAME] = data
        return dict2return

    @staticmethod
    async def correct_access_token(
        message: types.Message,
        _: w_input.ManagedTextInput[str],
        dialog_manager: DialogManager,
        data: str,
    ) -> None:
        await message.delete()
        log_msg = await message.answer("Получен API-токен, проверка...")
        vk = AsyncVkApi(token=data)
        try:
            # await vk.auth(reauth=True, token_only=True)
            vk_user = (
                await retry_coroutine(
                    vk.get_api().users.get,
                    kwargs={"name_case": "gen"},
                )
            )[0]
        except Exception as ex:  # type: ignore[broad-exception-caught]
            logger.warning("Didn't logged in", exc_info=True)
            await retry_coroutine(
                log_msg.reply,
                args=(f"Поймана ошибка при проверке: {ex}.",),
            )

            return
        full_name = " ".join(
            (
                *(
                    x
                    for x in (
                        vk_user.get("last_name"),
                        vk_user.get("first_name"),
                    )
                    if x
                ),
                (f"({vk_user['id']})"),
            ),
        )
        await retry_coroutine(
            log_msg.reply,
            args=(f"API-токен валиден, выполнен вход от имени {full_name}",),
        )
        dialog_manager.dialog_data[AccessTokenThings.VK_KEY_NAME] = data
        await retry_coroutine(dialog_manager.next)

    @staticmethod
    async def wrong_access_token(
        message: types.Message,
        _: w_input.ManagedTextInput[str],
        dialog_manager: DialogManager,
        error: ValueError,
    ) -> None:
        user = await load_user_from_data(dialog_manager=dialog_manager)

        logger.debug(
            "got wrong token",
            from_user=user.full_name,
            from_id=user.id,
            error=error,
        )
        await message.answer(
            "Введённое вами значение не похоже на access_token (vk1.a...)",
        )

    @staticmethod
    async def remove_access_token(
        event: types.CallbackQuery,
        _: w_kbd.Button,
        dialog_manager: DialogManager,
        # selected_id: int,
    ) -> None:
        user = await save_user_to_data(
            user=event.from_user,
            dialog_manager=dialog_manager,
        )

        token = await UserSettingsManager(user.id).token.get()
        dialog_manager.dialog_data.setdefault(
            AccessTokenThings.VK_KEY_NAME,
            token,
        )

    @staticmethod
    async def save_access_token(
        event: types.CallbackQuery,
        _: w_kbd.Button,
        dialog_manager: DialogManager,
        # selected_id: int,
    ):
        user = await save_user_to_data(
            user=event.from_user,
            dialog_manager=dialog_manager,
        )

        logger.debug("saving access_token for user", user_id=user.id)

        new_access_token = dialog_manager.dialog_data.get(
            AccessTokenThings.VK_KEY_NAME,
            None,
        )
        if new_access_token is None:
            return logger.warning("Didn't found user_id!")

        await UserSettingsManager(user.id).token.set(vk_token=new_access_token)
        string_to_answer = "Сохраняю токен..."
        # if event.message is not None:
        #     return await event.message.answer(string_to_answer)
        return await event.answer(string_to_answer)

    class MyRender:  # type: ignore[too-few-public-methods]
        @staticmethod
        async def render_markup(
            data: dict,  # type: ignore[unused-argument]
            manager: DialogManager,
            keyboard: list[
                list[types.InlineKeyboardButton | types.KeyboardButton]
            ]
            | list[list[types.KeyboardButton]],
        ) -> MarkupVariant:
            user = await load_user_from_data(manager)
            kbd = cast("list[list[types.InlineKeyboardButton]]", keyboard)

            token = (
                await UserSettingsManager(user.id).token.get() or "Неизвестно"
            )
            button = types.InlineKeyboardButton(
                text="Cкопировать токен",
                copy_text=types.CopyTextButton(text=token),
            )
            kbd.append([button])
            return types.InlineKeyboardMarkup(inline_keyboard=kbd)

    dialog = Dialog(
        Window(
            w_text.Const(
                "Вы можете скопировать текущий токен или ввести новый токен. \n\n"
                'При нажатии на кнопку "(1) Получить новый токен" вы будете отправлены '
                "на сайт https://vkhost.github.io/, с помощью которого сможете "
                "получить access_token.\n\n"
                'При нажатии на вторую кнопку "(2) Получить новый токен" будет выполнен '
                '"вход", будто бы через VK Connect\n\nНадо будет скопировать часть адресной '
                "строки от <b>access_token=</b> до <b>&expires_in</b>. Например:"
                "\n - Получилась ссылка <code>https://oauth.vk.com/blank.html"
                "#access_token=vk1.a.КУЧА-БУКВ&expires_in=0&user_id=0123</code>"
                "\n - Из этой ссылки вам надо будет прислать боту <code>vk1.a.КУЧА-БУКВ</code>",
            ),
            w_kbd.Url(
                id="vk_apikey_url",
                text=w_text.Const(
                    "(1) Получить новый токен (vkhost.github.io)",
                ),
                url=w_text.Format(r"https://vkhost.github.io/"),
            ),
            w_kbd.Url(
                id="vk_apikey_url2",
                text=w_text.Const("(2) Получить новый токен (как VK Connect)"),
                url=w_text.Format(
                    "https://oauth.vk.com/authorize"
                    "?client_id=6463690"
                    "&scope=139272"
                    "&redirect_uri=https://oauth.vk.com/blank.html"
                    "&display=page"
                    "&response_type=token"
                    "&revoke=1"
                    # "https://oauth.vk.com/authorize"
                    # "?client_id=2685278"  # as Kate Mobile
                    # f"&scope={  # we need:
                    #    2**16  # offline (with diff IP... thx to VPN)
                    #    + 2**12  # messages.* methods
                    #    + 2**2  # photos.* methods
                    # }"
                    # "&redirect_uri=https://oauth.vk.com/blank.html"  # to blank page
                    "&display=page"  # as separate page
                    "&response_type=token"  # we need just token
                    "&revoke=1",  # idk
                ),
            ),
            w_input.TextInput(
                "vk_apikey_input",
                type_factory=str_access_token,
                # filter=F.w_text.regexp(re_access_token),
                on_success=correct_access_token,
                on_error=wrong_access_token,
            ),
            w_kbd.Cancel(w_text.Const("Отмена")),
            getter=on_write_token,
            state=TGSettingStates.ApiKey.SELECT,
            markup_factory=MyRender,
            preview_add_transitions=[
                w_kbd.SwitchTo(
                    text=w_text.Const(""),
                    id="back2settings",
                    state=TGSettingStates.MENU,
                ),
            ],
        ),
        Window(
            w_text.Format("Хотите сохранить токен?"),
            w_kbd.Cancel(w_text.Const("Да"), on_click=save_access_token),
            w_kbd.Back(w_text.Const("Нет"), on_click=remove_access_token),
            state=TGSettingStates.ApiKey.CONFIRM,
            markup_factory=MyRender,
            preview_add_transitions=[
                w_kbd.SwitchTo(
                    text=w_text.Const(""),
                    id="back2settings",
                    state=TGSettingStates.MENU,
                ),
            ],
        ),
    )


class ResetSavedDataThings:
    @staticmethod
    async def getter_reset_saved_data(
        dialog_manager: DialogManager,
        **data: dict[str, Any],
    ) -> dict[str, Any]:
        if not isinstance(dialog_manager.event, types.CallbackQuery):
            logger.error(
                f"wtf excepted CallbackQuery but got {type(dialog_manager.event)}",
                event_object=dialog_manager.event,
            )
            return {
                "message": f"Неизвестное действие: ожидалось нажатие на кнопку, но получено событие {escape(str(type(dialog_manager.event)))}.",
            }
        user_id = dialog_manager.event.from_user.id
        settings_manager = UserSettingsManager(user_id)
        prev_user_info = await settings_manager.user.get()
        await settings_manager.user.set(ts=None, pts=None)

        return {
            "message": formatting.as_line(
                "Сброс данных выполнен.",
                formatting.as_marked_section(
                    "Ваши предыдущие данные",
                    formatting.as_key_value(
                        "pts",
                        formatting.Code(escape(str(prev_user_info.pts))),
                    ),
                    formatting.as_key_value(
                        "ts",
                        formatting.Code(escape(str(prev_user_info.ts))),
                    ),
                ),
            ).as_html(),
        }

    dialog = Dialog(
        Window(
            w_text.Const("Хотите сбросить сохранённые события?"),
            w_kbd.Next(w_text.Const("Да")),
            w_kbd.Cancel(w_text.Const("Нет")),
            state=TGSettingStates.ResetSavedData.CONFIRM,
            preview_add_transitions=[
                w_kbd.SwitchTo(
                    text=w_text.Const(""),
                    id="back2settings",
                    state=TGSettingStates.MENU,
                ),
            ],
        ),
        Window(
            w_text.Multi(
                w_text.Const(
                    "Выполняется сброс сохранённых событий…",
                    when=~F["message"],
                ),
                w_text.Format(
                    "Сообщение от обработчика сброса сохранённых событий: {message}",
                    when=F["message"],
                ),
            ),
            w_kbd.Cancel(w_text.Const("Продолжить"), when=F["message"]),
            state=TGSettingStates.ResetSavedData.PROCESSING,
            getter=getter_reset_saved_data,
            preview_add_transitions=[
                w_kbd.SwitchTo(
                    text=w_text.Const(""),
                    id="back2settings",
                    state=TGSettingStates.MENU,
                ),
            ],
        ),
    )


rt = Router(name=__name__)
logger = getLogger(__name__)


common_dialog = Dialog(
    Window(
        w_text.Format("Ваш чёрный список: {chats_blacklist}"),
        w_kbd.Start(
            w_text.Const("Изменить чёрный список"),
            id="vk_blacklist_start",
            state=TGSettingStates.Blacklist.SELECT,
            on_click=BlacklistThings.check_blacklist_access,
            mode=StartMode.NORMAL,
        ),
        w_kbd.Start(
            w_text.Const("Изменить/Получить сохранённый API-токен"),
            id="vk_apikey_start",
            state=TGSettingStates.ApiKey.SELECT,
            on_click=save_user_to_data_on_click,
            mode=StartMode.NORMAL,
        ),
        w_kbd.Start(
            w_text.Const("Сбросить сохранённые события"),
            id="vk_reset_saved_data_start",
            state=TGSettingStates.ResetSavedData.CONFIRM,
            on_click=save_user_to_data_on_click,
            mode=StartMode.NORMAL,
        ),
        w_kbd.Cancel(
            w_text.Const("Назад"),
            on_click=save_user_to_data_on_click,
        ),
        state=TGSettingStates.MENU,
        getter=BlacklistThings.chats_getter,
    ),
)


rt.include_routers(
    common_dialog,
    BlacklistThings.dialog,
    AccessTokenThings.dialog,
    ResetSavedDataThings.dialog,
)
