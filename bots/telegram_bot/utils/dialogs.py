from collections.abc import Awaitable, Callable
from html import escape
from typing import TypeVar

from aiogram import Bot, types
from aiogram_dialog import DialogManager
from aiogram_dialog.widgets.common import BaseWidget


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
        user=callback_query.from_user, dialog_manager=dialog_manager,
    )


async def load_user_from_data(
    dialog_manager: DialogManager,
) -> types.User:
    user: types.User | dict | None = dialog_manager.dialog_data.get("user", None)
    if user is None:
        if (
            isinstance(dialog_manager.event, types.ErrorEvent)
            or dialog_manager.event.from_user is None
        ):
            msg = f"Didn't got user... Event caused: {dialog_manager.event}"
            raise RuntimeError(
                msg,
                dialog_manager.event,
            )
        user = dialog_manager.event.from_user
        dialog_manager.dialog_data["user"] = user.model_dump()

    elif not isinstance(user, types.User):
        try:
            return types.User.model_validate(user)
        except Exception as ex:
            msg = f"Got non-user from dialog data in {dialog_manager.dialog_data["user"]=!r}"
            raise RuntimeError(
                msg,
            ) from ex
    return user


async def send_message_in_chunks(bot: Bot, chat_id: int, text: str) -> None:
    for chunk in [text[i * 4096 : (i + 1) * 4096] for i in range(len(text) // 4096)]:
        await bot.send_message(chat_id, escape(chunk))


T = TypeVar("T")


async def retry_coroutine[T](
    func: Callable[..., Awaitable[T]],
    args: tuple = (),
    kwargs: dict | None = None,
    retries=10,
) -> T:
    """Await function until result or N retries.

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
        return await retry_coroutine(func, args=args, kwargs=kwargs, retries=retries)
