from aiogram import Router, Bot, types
from aiogram.filters import Command, StateFilter
from aiogram.utils import formatting
from aiogram_dialog import Dialog, Window, DialogManager, StartMode, ShowMode
from aiogram_dialog.widgets.common import BaseWidget
from aiogram_dialog.widgets.text import Const
from aiogram_dialog.widgets.kbd import Next, Start
from utils.config import OWNER_ID

from aiogram_dialog.api.exceptions import NoContextError
from ..utils.fsm_states import (
    TGCommonStates,
    TGEchoStates,
    VKBotStates,
    TGSettingStates,
)
from utils.my_logging import getLogger
import traceback
from . import save_user_to_data, load_user_from_data, send_message_in_chunks


logger = getLogger(__name__)
rt = Router(name=__name__)


HELP_MENU = formatting.as_marked_section(
    "That you can do:",
    "Use as echo-bot (repeat messages)",
    "Start getting messages from VK",
    "Tune settings (VK's token for example)",
).as_html()


async def echo_action(
    msg: types.Message, widget: BaseWidget, dialog_manager: DialogManager
):
    dialog_manager.show_mode = ShowMode.EDIT
    await msg.copy_to(msg.chat.id)


common_dialog = Dialog(
    Window(
        Const("Hello! I an multifunctional bot (for now, later just VK-bot)."),
        Next(
            Const("Ok and?"),
            on_click=save_user_to_data,
        ),
        state=TGCommonStates.START,
    ),
    Window(
        Const(HELP_MENU),
        Start(
            text=Const("Start getting messages"),
            id="bot_menu",
            state=VKBotStates.BEFORE_POLLING,
            on_click=save_user_to_data,
        ),
        Start(
            text=Const("Settings"),
            id="settings_menu",
            state=TGSettingStates.MENU,
            on_click=save_user_to_data,
        ),
        Start(
            text=Const("Repeat messages"),
            id="echo_menu",
            state=TGEchoStates.MENU,
            on_click=save_user_to_data,
        ),
        state=TGCommonStates.MENU,
    ),
)


@rt.error()
async def error_handler(error: types.ErrorEvent, bot: Bot):
    logger.critical(
        "Critical error caused by %s", error.exception, exc_info=True
    )

    error_str = "".join(traceback.format_exception(error.exception, limit=3))
    await send_message_in_chunks(bot, OWNER_ID, error_str)


@rt.message(StateFilter(None), Command("start"))
async def cmd_start(_: types.Message, dialog_manager: DialogManager):
    try:
        dialog_manager.current_context()
    except NoContextError:
        await dialog_manager.start(
            TGCommonStates.START,
            mode=StartMode.RESET_STACK,
            show_mode=ShowMode.AUTO,
        )


@rt.message(~StateFilter(None), Command("cancel"))
async def cancel_state(msg: types.Message, dialog_manager: DialogManager):
    await dialog_manager.reset_stack()


rt.include_router(common_dialog)
