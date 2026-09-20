from aiogram import Router
from structlog import getLogger

logger = getLogger(__name__)

rt = Router(name=__name__)
included_routers = set()


def get_rt():
    from bots.telegram_bot.handlers.handler_common import rt as common_rt
    from bots.telegram_bot.handlers.handler_dev import rt as dev_rt
    from bots.telegram_bot.handlers.handler_echo import rt as echo_rt
    from bots.telegram_bot.handlers.handler_settings import rt as settings_rt
    from bots.telegram_bot.handlers.handler_vk import rt as vk_rt
    from bots.telegram_bot.handlers.handler_vk_send import rt as vk_send_rt

    routers = [
        dev_rt,
        vk_rt,
        vk_send_rt,
        common_rt,
        echo_rt,
        settings_rt,
    ]
    for _idx, r in enumerate(routers):
        if r in included_routers:
            continue
        try:
            rt.include_router(r)
        except RuntimeError:
            raise
        included_routers.add(r)

    return rt


__all__ = [
    "get_rt",
]
