from aiogram import Router
from aiogram.filters import Command, StateFilter
from aiogram.types import Message, ReplyParameters
from aiogram_dialog import Dialog, DialogManager, ShowMode, StartMode, Window
from aiogram_dialog.api.exceptions import NoContextError
from aiogram_dialog.widgets.input import MessageInput
from aiogram_dialog.widgets.kbd import Back, Cancel, Next, Row
from aiogram_dialog.widgets.text import Const
from structlog import getLogger

from bots.telegram_bot.utils.fsm_states import TGEchoStates, VKBotStates

logger = getLogger(__name__)
rt = Router(name=__name__)


async def echo_action(msg: Message, _, dialog_manager: DialogManager) -> None:
    dialog_manager.show_mode = ShowMode.NO_UPDATE
    await msg.copy_to(
        msg.chat.id,
        reply_parameters=ReplyParameters(
            message_id=msg.message_id,
            chat_id=msg.chat.id,
            allow_sending_without_reply=True,
        ),
    )
    dialog_manager.show_mode = ShowMode.EDIT


common_dialog = Dialog(
    Window(
        Const("Просто напиши что-нибудь и я отправлю тоже самое"),
        Row(
            Cancel(Const("Не надо")),
            Next(Const("ладно")),
        ),
        state=TGEchoStates.MENU,
    ),
    Window(
        Const("Теперь пиши. Я жду"),
        MessageInput(echo_action),
        Back(Const("Отмена")),
        state=TGEchoStates.ECHO,
    ),
)


@rt.message(StateFilter(None), Command("echo"))
async def cmd_start(_: Message, dialog_manager: DialogManager) -> None:
    try:
        dialog_manager.current_context()
    except NoContextError:
        await dialog_manager.start(
            VKBotStates.BEFORE_POLLING,
            mode=StartMode.NEW_STACK,
            show_mode=ShowMode.AUTO,
        )


# @rt.message(~StateFilter(None), Command("cancel"))
# async def cancel_state(msg: Message, dialog_manager: DialogManager):
#     await dialog_manager.reset_stack()


rt.include_router(common_dialog)
