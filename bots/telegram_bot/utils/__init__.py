import pathlib
from html import escape
from typing import Awaitable, Callable, TypeVar
from aiogram.client.default import DefaultBotProperties
from aiogram import Bot, Dispatcher, types
from aiogram_dialog import setup_dialogs, DialogManager
from aiogram_dialog.widgets.common import BaseWidget
from bots.telegram_bot.utils.my_middlewares import CooldownMiddleware
from bots.telegram_bot.utils.my_aiosqlitestore import AioSQLStorage
from utils.config import Config, OWNER_ID
from . import config
from . import my_aiosqlitestore
from . import my_middlewares
from . import my_routers
from . import fsm_states
from . import my_vk
from ..handlers.routers import get_rt


async def get_bot() -> tuple[Bot, Dispatcher]:
    return await make_bot(), make_dispatcher()


async def make_bot():
    # bot_ = getattr(make_bot, "result", None)
    # if bot_ is not None:
    #     return bot_

    bot = Bot(
        token=(await Config(OWNER_ID).load_values())._BOT_TOKEN,
        default=DefaultBotProperties(parse_mode="html"),
    )
    # setattr(make_bot, "result", bot)
    return bot


def make_dispatcher():
    # dp_ = getattr(make_dispatcher, "result", None)
    # if dp_ is not None:
    #     return dp_

    dp = Dispatcher(
        storage=AioSQLStorage(str(pathlib.Path("data", "fsm_storage.db"))),
        name="VkBottle",
    )

    dp.message.middleware(CooldownMiddleware(1))
    dp.callback_query.middleware(CooldownMiddleware(1))
    dp.include_router(get_rt())
    # include_routers(dp)
    dialog_bg_factory = setup_dialogs(dp)
    dp["dialog_bg_factory"] = dialog_bg_factory

    # setattr(make_dispatcher, "result", dp)
    return dp


async def save_user_to_data(
    user: types.User,
    dialog_manager: DialogManager,
):
    dialog_manager.dialog_data["user"] = user.model_dump()
    return user


async def save_user_to_data_on_click(
    callback_query: types.CallbackQuery,
    widget: BaseWidget,
    dialog_manager: DialogManager,
) -> types.User:
    return await save_user_to_data(
        user=callback_query.from_user, dialog_manager=dialog_manager
    )


async def load_user_from_data(
    dialog_manager: DialogManager,
) -> types.User:
    user: types.User | dict | None = dialog_manager.dialog_data.get(
        "user", None
    )
    if user is None:
        if (
            isinstance(dialog_manager.event, types.ErrorEvent)
            or dialog_manager.event.from_user is None
        ):
            raise RuntimeError(
                f"Didn't got user... Event caused: {dialog_manager.event}",
                dialog_manager.event,
            )
        user = dialog_manager.event.from_user
        dialog_manager.dialog_data["user"] = user.model_dump()

    elif not isinstance(user, types.User):
        try:
            return types.User.model_validate(user)
        except Exception as ex:
            raise RuntimeError(
                f"Got non-user from dialog data in {dialog_manager.dialog_data["user"]=!r}"
            ) from ex
    return user


async def send_message_in_chunks(bot: Bot, chat_id: int, text: str):
    for chunk in [
        text[i * 4096 : (i + 1) * 4096] for i in range(len(text) // 4096)
    ]:
        await bot.send_message(chat_id, escape(chunk))


T = TypeVar("T")


async def retry_coroutine(
    func: Callable[..., Awaitable[T]],
    args: tuple = (),
    kwargs: dict | None = None,
    retries=10,
) -> T:
    """Await function until result or N retries

    Args:
        func (Awaitable[T]): Function-coroutine
        retries (int, optional): How many time need to repeat function. Defaults to 10.

    Returns:
        T: Result from function
    """
    if kwargs is None:
        kwargs = {}
    retries = min(retries, 10)
    if retries <= 0:
        return await func(*args, **kwargs)

    try:
        return await func(*args, **kwargs)
    except Exception:
        retries -= 1
        if retries <= 0:
            raise
        return await retry_coroutine(
            func, args=args, kwargs=kwargs, retries=retries
        )


__all__ = [
    "config",
    "my_aiosqlitestore",
    "my_middlewares",
    "my_routers",
    "fsm_states",
    "my_vk",
    "get_bot",
    "make_bot",
    "make_dispatcher",
]
