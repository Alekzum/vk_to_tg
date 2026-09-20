import pathlib

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram_dialog import setup_dialogs

from bots.telegram_bot.utils.aiosqlitestore import AioSQLStorage
from bots.telegram_bot.utils.middlewares import CooldownMiddleware
from utils.config import OWNER_ID, Config

from .routers import get_rt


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
