import html
from typing import Any, Callable, TypeIs
from contextlib import suppress
import asyncio
import re

from aiogram import Router, Bot, F, exceptions
import aiogram
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery, ReplyParameters
from aiogram_dialog import (
    BaseDialogManager,
    Dialog,
    Window,
    DialogManager,
    BgManagerFactory,
)
from aiogram_dialog.api.entities.modes import ShowMode
from aiogram_dialog.widgets.text import Const, Multi, Format
from aiogram_dialog.widgets.kbd import (
    Next,
    Back,
    Row,
    Cancel,
)
from aiogram_dialog.widgets.input import MessageInput
from pyrogram import types

from bots.telegram_bot.utils.dialogs import save_user_to_data
from utils.config import Config
from utils.vk_api import get_vk_api

from bots.vk_bot.main import main
from utils.interface import get_users
from utils.interface import vk_interface
from utils.interface.user_settings import UserSettingsManager
from utils.exceptions import create_task_helper
from utils.my_logging import getLogger


from ...interface import MyTelegram
from ..utils.fsm_states import TGCommonStates, VKBotStates
from ..utils import (
    load_user_from_data,
    save_user_to_data_on_click,
)


logger = getLogger(__name__)
rt = Router(name=__name__)

tasks: dict[int, asyncio.Task] = {}
CHATS_PAGE_LEN = 6


# # region edit_message
# # read button
# @rt.edited_message()
# async def edit_message():
#     pass


# region read_message
@rt.callback_query(
    F.data.startswith("read") & F.data.split(":")[1:].as_("data")
)
async def read_message(callback_query: CallbackQuery, data: list[str]):
    async def answer(text):
        try:
            await callback_query.answer(text)
        except exceptions.TelegramBadRequest:
            pass
        if callback_query.message:
            return await callback_query.message.answer(
                text,
                reply_parameters=ReplyParameters(
                    message_id=callback_query.message.message_id
                ),
            )
        return None

    usr = callback_query.from_user
    # usr = msg.from_user.id
    logger.debug("read_message", user_id={usr.id})
    vk_peer_id, vk_msg_id = int(data[0]), int(data[1])

    api = await get_vk_api(user_id=usr.id)

    if vk_peer_id is None:
        return await answer("Не найден диалог")
    conversation = await api.get_conversation(peer_id=vk_peer_id)
    if not conversation:
        return await answer("Не найден диалог")
    elif isinstance(conversation, int):
        api.cache
        return await answer(
            "Не найдена подробная информация про данный диалог."
        )
    elif conversation["in_read"] >= vk_msg_id:
        if isinstance(callback_query.message, Message):
            await callback_query.message.edit_reply_markup()
        return await answer("Сообщение уже прочитано")

    vk_message = await api.get_message(message_ids=vk_msg_id)
    if not vk_message:
        return await answer("Не найдено сообщение")
    if vk_message.peer_id != vk_peer_id:
        return await answer(
            "Неверный идентификатор диалога у сообщения (как-то)"
        )

    msg = await answer("Reading message...")
    await api.read_message(peer_id=vk_peer_id, message_id=vk_msg_id)
    if isinstance(callback_query.message, Message):
        await callback_query.message.edit_reply_markup()

    await vk_interface.mark_vk_msg_as_read(
        tg_chat_id=usr.id, vk_msg_id=vk_msg_id
    )
    if isinstance(callback_query.message, Message):
        await callback_query.message.edit_reply_markup()
    if msg:
        await msg.delete()


# region start_polls
async def prepare_done_callback(user_id: int, bg_manager: BaseDialogManager):
    """Maker for function to `task.add_done_callback()`.
    It'll check - VK fetcher finished with exception or not.

    If it with exception then Background Dialog Manager will
    set user's state/window into "before polling" and send
    notification about exception

    Else just send notification about success finish

    Args:
        user_id (int): User's ID
        bg_manager (BaseDialogManager): Background dialog_manager

    Returns:
        Callable: Function to provide into `task.add_done_callback()`
    """
    tg = MyTelegram(chat_id=user_id)
    await tg.init()

    def is_exception(obj: Any) -> TypeIs[BaseException]:
        return isinstance(obj, BaseException)

    def task_post_run(future: asyncio.Task[Any]):
        if future.cancelled():
            ex = asyncio.CancelledError("cancelled")
        else:
            ex = future.exception()

        async def inner(ex: BaseException | None = None):
            if not is_exception(ex):
                await UserSettingsManager(user_id).state.set(False)
                return await tg.send_text(
                    "Получение сообщений благополучно завершено"
                )
            elif isinstance(ex, asyncio.CancelledError):  # by shutdown
                return
            await tg.send_text(
                f"Получение сообщений досрочно завершено из-за ошибки {html.escape(str(ex))}"
            )
            await UserSettingsManager(user_id).state.set(False)
            await bg_manager.switch_to(
                VKBotStates.BEFORE_POLLING, show_mode=ShowMode.DELETE_AND_SEND
            )

        return future.get_loop().create_task(inner(ex=ex))

    return task_post_run


# Polling
# @rt.startup()
async def start_polls(bot: Bot, dialog_bg_factory: BgManagerFactory):
    users = await get_users()
    for user in users:
        bg_manager = dialog_bg_factory.bg(
            bot, user_id=user.tg_id, chat_id=user.tg_id
        )
        polling_state_manager = UserSettingsManager(user.tg_id).polling_state
        if await polling_state_manager.get():
            await polling_state_manager.set(False)
            await run_task(bot=bot, user_id=user.tg_id, bg_manager=bg_manager)


async def run_task(bot: Bot, user_id: int, bg_manager: BaseDialogManager):
    """Run user's VK fetcher. User's polling state should be False to run

    Args:
        bot (Bot): Telegram bot
        user_id (int): User's ID
        bg_manager (BaseDialogManager): To provide into function `prepare_done_callback`\
        for sending user into previous state in case of exception at running\
        VK fetcher
    """

    config = await Config.load_user_values(user_id)
    logger.debug(
        "polling_state",
        user_polling_state=config.polling_state,
        user_id=user_id,
    )
    polling_state_manager = UserSettingsManager(user_id).polling_state
    # breakpoint()
    task_done_callback: Callable[
        ..., asyncio.Task[types.Message | None]
    ] = await prepare_done_callback(
        user_id=config.chat_id, bg_manager=bg_manager
    )
    if not config.polling_state:
        await polling_state_manager.set(True)
        logger.info("starting polling...", user_id=config.chat_id)
        # msg = \
        await bot.send_message(config.chat_id, "Начато получение сообщений...")
        task = create_task_helper(
            main(config.chat_id), name=f"polling_{config.chat_id}"
        )
        tasks[config.chat_id] = task
        # await task
        task.add_done_callback(lambda _: tasks.pop(config.chat_id, None))
        task.add_done_callback(task_done_callback)


# region stop_polls
# @rt.shutdown()
async def stop_polls(**kwargs):
    logger.debug("checking on shutdown", kwargs=kwargs, len_tasks=len(tasks))
    if not tasks:
        return

    for task in tasks.values():
        task.cancel("stopping bot...")

    await asyncio.gather(*tasks.values(), return_exceptions=False)


class HandlerVKThings:
    escape_regex = re.compile(r"\\([\`\*\_\{\}\[\]\\(\)\#\+\-\.\!])")

    # region get_tg_msg_text
    @staticmethod
    def get_text_from_tg_message(message: Message) -> str:
        return HandlerVKThings.escape_regex.sub("\\1", message.md_text)

    @staticmethod
    async def maybe_message(
        message: Message, widget: MessageInput, dialog_manager: DialogManager
    ):
        if not (usr := message.from_user):
            await message.answer("Неизвестный пользователь")
            return

        api = await get_vk_api(user_id=usr.id)

        msg_act = "send"
        msg_type = "text"
        msg_text = HandlerVKThings.get_text_from_tg_message(message)
        msg_photos = msg_to = msg_in = msg_name = None
        state = VKBotStates.Answer.MAYBE_CHOOSE_CHAT

        if photos := message.photo:
            msg_type = "photo"
            msg_photos = max(photos, key=lambda x: x.height).file_id

        if (rtm := message.reply_to_message) and (
            vk_id := await vk_interface.get_vk_id(
                tg_chat_id=message.chat.id, tg_msg_id=rtm.message_id
            )
        ):
            msg_to = vk_id
            vk_message = await api.get_message(message_ids=vk_id)
            if vk_message is not None:
                msg_in = vk_message.peer_id
                msg_name = await api.get_dialog(vk_message.peer_id)
                state = VKBotStates.Answer.SEND_MESSAGE
            else:
                await message.answer(
                    "Не удалось получить информацию про это сообщение из ВК"
                )

        # usr = msg.from_user.id
        logger.debug("maybe_answer", user_id={usr.id})

        msg_data = {
            "mgs_act": msg_act,
            "mgs_type": msg_type,
            "msg_text": msg_text,
            "mgs_photos": msg_photos,
            "mgs_to": msg_to,
            "msg_in": msg_in,
            "mgs_name": msg_name,
        }

        dialog_manager.dialog_data.update(msg_data)
        await dialog_manager.start(
            state,
            data=msg_data,
        )

    # region on_menu
    @staticmethod
    async def on_before_polling(dialog_manager: DialogManager, *_, **__):
        user = await load_user_from_data(dialog_manager=dialog_manager)
        bot: Bot = dialog_manager.middleware_data["bot"]
        assert user
        polling_state_manager = UserSettingsManager(user.id).polling_state
        polling_state = await polling_state_manager.get()
        if polling_state is None:
            return {"message": "Не нашли необходимые данные :("}

        ctx = dialog_manager.current_context()
        prev_state = ctx.state.group._get_all_states()[
            ctx.state.group._get_all_states().index(ctx.state) - 1
        ]
        if prev_state is VKBotStates.POLLING:
            prev_text = "Получение сообщений уже остановлено"
        elif prev_state is TGCommonStates.MENU:
            return {}
        else:
            prev_text = "Получение сообщений выключено"

        if not polling_state:
            return {"message": prev_text}

        task = tasks.get(user.id)
        if task is None:
            await polling_state_manager.set(False)
            return {
                "message": "Из-за неизвестной причины получение "
                "сообщений не было запущено",
            }

        msg = await bot.send_message(
            user.id, "Останавливаем получение сообщений..."
        )
        task.cancel("Stopping bot...")
        await polling_state_manager.set(False)
        with suppress(asyncio.CancelledError):
            await task
        await msg.delete()

        return {"message": "Получение сообщений остановлено"}

    # region on_start_polling
    @staticmethod
    async def on_polling(
        bot: Bot, dialog_manager: DialogManager, *args, **kwargs
    ):
        user = await load_user_from_data(dialog_manager=dialog_manager)
        assert user
        polling_state_manager = UserSettingsManager(user.id).polling_state
        result = await polling_state_manager.get()
        if result is None:
            return {"message": "Не нашли необходимые данные :("}

        ctx = dialog_manager.current_context()
        try:
            prev_state_index = (
                ctx.state.group._get_all_states().index(ctx.state) - 1
            )
            prev_state = ctx.state.group._get_all_states()[prev_state_index]
        except ValueError:  # previous state not found
            prev_state = None

        if prev_state in {VKBotStates.BEFORE_POLLING, None}:
            new_text = "Получение сообщений запущено"
        else:
            new_text = "Получение сообщений уже идёт"

        polling_state = result

        # if not polling_state and not tasks.get(user.id):
        if not polling_state:
            await run_task(
                bot=bot, user_id=user.id, bg_manager=dialog_manager.bg()
            )
            return {"message": "Получение сообщений начато"}
        return {"message": new_text}

    @rt.message(Command("start_polling"))
    @staticmethod
    async def start_polling_shortcut(
        message: aiogram.types.Message, dialog_manager: DialogManager
    ):
        await dialog_manager.start(VKBotStates.POLLING)
        

    @rt.message(Command("stop_polling"))
    @staticmethod
    async def stop_polling_shortcut(
        message: aiogram.types.Message, dialog_manager: DialogManager
    ):
        if message.from_user is not None:
            await save_user_to_data(user=message.from_user, dialog_manager=dialog_manager)
        await dialog_manager.switch_to(VKBotStates.BEFORE_POLLING)
        

    maybe_input = MessageInput(maybe_message)

    common_dialog = Dialog(
        Window(
            Multi(
                Const('Что бы начать получение сообщений, нажмите "далее"'),
                Format("{message}", when="message"),
            ),
            maybe_input,
            Row(
                Cancel(Const("Назад"), on_click=save_user_to_data_on_click),
                Next(Const("Далее"), on_click=save_user_to_data_on_click),
            ),
            state=VKBotStates.BEFORE_POLLING,
            getter=on_before_polling,
        ),
        Window(
            Multi(
                Const("Получаем сообщения..."),
                Format("{message}", when="message"),
            ),
            Back(Const("Отмена"), on_click=save_user_to_data_on_click),
            maybe_input,
            state=VKBotStates.POLLING,
            getter=on_polling,
            preview_add_transitions=[Next()],
        ),
    )


rt.include_router(HandlerVKThings.common_dialog)
