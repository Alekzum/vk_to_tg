# meta
import asyncio
from abc import ABCMeta, abstractmethod
from asyncio import iscoroutine
from collections.abc import Callable, Sequence
from inspect import iscoroutinefunction
from typing import (
    Any,
    Literal,
    Protocol,
    overload,
)

import structlog
from vk_api import vk_api

from utils.interface.user_settings import UserSettingsManager

from . import classes
from .raw import AsyncVkApi


def log_wrap(
    func: Callable,
) -> Callable:
    if not callable(func):
        msg = f"Excepted callable, not {type(func)}"
        raise ValueError(msg, func)

    def key_factory(args, kwargs):
        key_args = (args, kwargs)
        key_args_hash = hash(str(key_args))
        return key_args, key_args_hash

    async def inner_async(*args, **kwargs):
        key_args, key_args_hash = key_factory(args, kwargs)

        logger.debug(
            "calling async function",
            func=func,
            key_args=key_args,
            key_args_hash=key_args_hash,
        )
        try:
            result = await func(*args, **kwargs)
        except Exception:
            logger.exception(
                "Error when called func",
                func=func,
                key_args=key_args,
                key_args_hash=key_args_hash,
                exc_info=True,
            )
            raise
        else:
            logger.debug(
                "called function",
                func=func,
                key_args_hash=key_args_hash,
                result=result,
            )
            return result

    def inner_sync(*args, **kwargs):
        key_args, key_args_hash = key_factory(args, kwargs)

        logger.debug(
            "calling sync function",
            func=func,
            key_args=key_args,
            key_args_hash=key_args_hash,
        )
        try:
            result = func(*args, **kwargs)
        except Exception:
            logger.exception(
                "Error when called func",
                func=func,
                key_args=key_args,
                key_args_hash=key_args_hash,
                exc_info=True,
            )
            raise
        else:
            logger.debug(
                "called function",
                func=func,
                key_args_hash=key_args_hash,
                result=result,
            )
            return result

    if iscoroutinefunction(func):
        return inner_async

    return inner_sync


class MessageMeta(Protocol):
    id: int


class VKApiMeta[MT = MessageMeta](metaclass=ABCMeta):
    user_id: int
    token: str

    @abstractmethod
    def __init__(self, user_id: int) -> None:
        self.manager = UserSettingsManager(user_id)
        self.get_conversation = log_wrap(self.get_conversation)
        self.get_message = log_wrap(self.get_message)
        self.get_group = log_wrap(self.get_group)
        self.get_user = log_wrap(self.get_user)
        self.get_chat = log_wrap(self.get_chat)
        self.get_peer = log_wrap(self.get_peer)

    @abstractmethod
    async def init(self) -> None: ...

    @abstractmethod
    async def get_conversation(self, peer_id: int) -> dict[str, Any] | int: ...

    @overload
    async def get_message(self, message_ids: int) -> MT | None: ...
    @overload
    async def get_message(
        self,
        message_ids: Sequence[int],
    ) -> Sequence[MT | None]: ...
    @abstractmethod
    async def get_message(
        self,
        message_ids: int | Sequence[int],
    ) -> Sequence[MT | None] | MT | None: ...

    @abstractmethod
    async def get_group(self, group_id: int) -> str: ...
    @abstractmethod
    async def get_user(self, user_id: int) -> str: ...
    @abstractmethod
    async def get_chat(self, chat_id: int) -> str: ...
    async def get_peer(self, peer_id: int) -> str:
        return await get_dialog_name(self, peer_id)


class VKApi(VKApiMeta):
    def __init__(self, user_id: int) -> None:
        from .cache import CacheMethods

        super().__init__(user_id)
        self.cache = CacheMethods(self)

    async def init(
        self, cls: type[AsyncVkApi] | type[vk_api.VkApi] = AsyncVkApi,
    ) -> None:
        token = await self.manager.token.get()
        if token is None:
            msg = "Didn't got access token"
            raise RuntimeError(msg)
        self.api = AsyncVkApi(token=token)

    def _parse_message(self, raw) -> classes.Message:
        return classes.Message.model_validate(raw)  # pyright: ignore[reportReturnType]

    async def get_user(self, user_id: int) -> str:
        return await self.cache.get_user(user_id=user_id)

    async def get_chat(self, chat_id: int) -> str:
        return await self.cache.get_chat(chat_id=chat_id)

    async def get_group(self, group_id: int) -> str:
        return await self.cache.get_group(group_id=group_id)

    async def get_dialog(
        self,
        peer_id: int,
        dialog_type: Literal["chat", "user", "group", "email"] | None = None,
    ) -> str:
        if dialog_type == "email":
            dialog_type = "chat"
        return await self.cache.get_dialog(
            peer_id=peer_id,
            dialog_type=dialog_type,
        )

    async def get_conversation(self, peer_id: int) -> dict[str, Any] | int:
        return await self.cache.get_conversation(peer_id=peer_id)

    @overload
    async def get_message(self, message_ids: int) -> classes.Message | None: ...
    @overload
    async def get_message(
        self,
        message_ids: Sequence[int],
    ) -> list[classes.Message | None]: ...
    async def get_message(
        self,
        message_ids: int | Sequence[int],
    ) -> list[classes.Message | None] | classes.Message | None:
        if isinstance(message_ids, int):
            return await self.cache.get_message(message_id=message_ids)

        return await self.cache.get_messages(message_ids=message_ids)

    async def read_message(self, peer_id: int, message_id: int) -> bool:
        result = await asyncio.to_thread(self.api.method,
            method="messages.markAsRead",
            values={"peer_id": peer_id, "start_message_id": message_id},
        )
        if iscoroutine(result):
            return await result
        return result


class VKApiBottle(VKApiMeta):
    pass


async def get_dialog_name(api: VKApiMeta[Any], dialog_id: int) -> str:
    if not isinstance(dialog_id, int):
        msg = f"Excepted integer, not {type(dialog_id)}!"
        raise TypeError(msg)
    if dialog_id > 2000000000:
        return await api.get_chat(dialog_id)
    if dialog_id > 0:
        return await api.get_user(dialog_id)
    return await api.get_group(dialog_id)


async def get_vk_api(user_id: int):
    api = VKApi(user_id=user_id)
    await api.init(cls=vk_api.VkApi)
    return api


logger: structlog.typing.FilteringBoundLogger = structlog.get_logger(__name__)


__all__ = ["VKApi", "get_vk_api"]
