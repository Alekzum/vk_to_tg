import traceback
from typing import NoReturn

from aiogram import Bot, Router, types
from aiogram.filters import Command, StateFilter
from aiogram.utils import formatting
from aiogram_dialog import (
    BgManagerFactory,
    Dialog,
    DialogManager,
    ShowMode,
    StartMode,
    Window,
)
from aiogram_dialog.api.exceptions import NoContextError
from aiogram_dialog.widgets.common import BaseWidget
from aiogram_dialog.widgets.kbd import Next, Start
from aiogram_dialog.widgets.text import Const
from structlog import getLogger

from bots.telegram_bot.handlers.handler_vk import start_polls, stop_polls
from bots.telegram_bot.utils import save_user_to_data_on_click, send_message_in_chunks
from bots.telegram_bot.utils.fsm_states import (
    TGCommonStates,
    TGEchoStates,
    TGSettingStates,
    VKBotStates,
)
from utils.config import OWNER_ID

logger = getLogger(__name__)
rt = Router(name=__name__)


async def echo_action(
    message: types.Message, _: BaseWidget, dialog_manager: DialogManager,
) -> None:
    dialog_manager.show_mode = ShowMode.EDIT
    await message.copy_to(message.chat.id)


common_dialog = Dialog(
    Window(
        Const(
            "Привет! Я мультифункциональный бот (пока что, потом просто бот для ВК).",
        ),
        Next(
            Const("И что?"),
            on_click=save_user_to_data_on_click,
        ),
        state=TGCommonStates.START,
    ),
    Window(
        Const(
            formatting.as_marked_section(
                "Вот, что вы можете:",
                "Начать получать сообщения из ВК",
                "Использовать меня, как эхо-бота (повторять сообщения)",
                "Поменять настройки (Например токен для ВК)",
            ).as_html(),
        ),
        Start(
            text=Const("Начать получать сообщения"),
            id="bot_menu",
            state=VKBotStates.BEFORE_POLLING,
            on_click=save_user_to_data_on_click,
        ),
        Start(
            text=Const("Повторять сообщения"),
            id="echo_menu",
            state=TGEchoStates.MENU,
            on_click=save_user_to_data_on_click,
        ),
        Start(
            text=Const("Настройки"),
            id="settings_menu",
            state=TGSettingStates.MENU,
            on_click=save_user_to_data_on_click,
        ),
        state=TGCommonStates.MENU,
    ),
)


@rt.error()
async def error_handler(error: types.ErrorEvent, bot: Bot) -> NoReturn:
    logger.critical("Critical error caused by %s", error.exception)

    error_str = "".join(traceback.format_exception(error.exception, limit=3))
    await send_message_in_chunks(bot, OWNER_ID, error_str)
    raise error.exception


@rt.message(StateFilter(None), Command("start"))
async def cmd_start(message: types.Message, dialog_manager: DialogManager) -> None:
    await message.delete()
    try:
        dialog_manager.current_context()
    except NoContextError:
        await dialog_manager.start(
            TGCommonStates.START,
            mode=StartMode.RESET_STACK,
            show_mode=ShowMode.AUTO,
        )


@rt.message(~StateFilter(None), Command("cancel"))
async def cancel_state(message: types.Message, dialog_manager: DialogManager) -> None:
    await message.delete()
    await dialog_manager.reset_stack()


# Polling
@rt.startup()
async def startup(bot: Bot, dialog_bg_factory: BgManagerFactory) -> None:
    await start_polls(bot, dialog_bg_factory)


@rt.shutdown()
async def shutdown(**kwargs) -> None:
    await stop_polls(**kwargs)


rt.include_router(common_dialog)
