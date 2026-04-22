from aiogram import Router
from utils.my_logging import getLogger
from aiogram import Bot, types
from aiogram_dialog import DialogManager
from aiogram_dialog.widgets.common import BaseWidget
from html import escape

logger = getLogger(__name__)

rt = Router(name=__name__)
included_routers = set()


def get_rt():
    from .handler_dev import rt as dev_rt
    from .handler_common import rt as common_rt
    from .handler_echo import rt as echo_rt
    from .handler_vk import rt as vk_rt
    from .handler_vk_send import rt as vk_send_rt
    from .handler_settings import rt as settings_rt

    routers = [
        dev_rt,
        vk_rt,
        vk_send_rt,
        common_rt,
        echo_rt,
        settings_rt,
    ]
    for idx, r in enumerate(routers):
        if r in included_routers:
            continue
        try:
            rt.include_router(r)
        except RuntimeError:
            print(idx, rt, r)
            raise
        included_routers.add(r)

    return rt


async def save_user_to_data(
    callback_query: types.CallbackQuery,
    widget: BaseWidget,
    dialog_manager: DialogManager,
):
    if not isinstance(callback_query.from_user, types.User):
        raise RuntimeError(f"Got non-user in from_user in {callback_query=!r}")
    dialog_manager.dialog_data["user"] = user = callback_query.from_user
    return user


async def load_user_from_data(
    dialog_manager: DialogManager,
):
    user = dialog_manager.dialog_data["user"]
    if not isinstance(user, types.User):
        raise RuntimeError(
            f"Got non-user from dialog data in {dialog_manager.dialog_data["user"]=!r}"
        )
    return user


async def send_message_in_chunks(bot: Bot, chat_id: int, text: str):
    for chunk in [
        text[i * 4096 : (i + 1) * 4096] for i in range(len(text) // 4096)
    ]:
        await bot.send_message(chat_id, escape(chunk))
