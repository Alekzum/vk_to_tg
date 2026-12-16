import asyncio
import json
import pathlib
import pickle
from abc import abstractmethod
from asyncio import iscoroutine
from collections.abc import Sequence
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError
from structlog import getLogger

from .classes import Message
from .vk_api import VKApi


class CacheItem(BaseModel):
    value: dict[str, Any]
    TTL: int = 5


class MemoryCache(BaseModel):
    items: dict[int, CacheItem] = Field(default_factory=dict)

    # @abstractmethod
    # def update(self, id: int, value: dict[str, Any]) -> None: ...
    # @abstractmethod
    # async def get(self, api: VKApi, id: int) -> str: ...
    # @abstractmethod
    # async def update_info(self, api: VKApi, id: int) -> tuple[bool, str]: ...


class MemoriesCache(BaseModel):
    items: dict[int, CacheItem] = Field(default_factory=dict)

    # @abstractmethod
    # def update(self, id: int, value: dict[str, Any]) -> None: ...
    # @abstractmethod
    # async def get(self, api: VKApi, ids: Sequence[int]) -> Sequence[str]: ...
    # @abstractmethod
    # async def update_info(
    #     self, api: VKApi, ids: Sequence[int]
    # ) -> Sequence[str]: ...


class CacheLambda(MemoryCache):
    api_method: str

    @abstractmethod
    def api_args(self, id: int) -> dict[str, Any]: ...

    def response_parser(
        self, obj: Any, kwargs: dict[str, Any],
    ) -> dict[str, Any]:
        """Full object from raw response."""
        if isinstance(obj, list):
            return obj[0]

        items = obj.get("items", None)
        if items:
            return obj["items"][0]
        if items is not None:  # ["items"] just empty
            return {}

        return obj

    @abstractmethod
    def result_parser(self, result: dict[str, Any]) -> Any:
        """Something from full object."""
        return result

    def update(self, id: int, value: dict[str, Any], TTL=5) -> None:
        self.items[id] = CacheItem(value=value, TTL=TTL)

    async def update_info(self, api: VKApi, id: int) -> tuple[bool, Any]:
        """Saving full object in internal cache and returns title (or json string)."""
        kwargs = self.api_args(id)  # only one ID provided

        raw_info: Any = await asyncio.to_thread(
            api.api.get_api()._vk.method,
            method=self.api_method,
            values=kwargs,
        )
        if iscoroutine(raw_info):
            raw_info = await raw_info

        logger.debug(
            "update info",
            api_method=self.api_method,
            id=id,
            raw_info=raw_info,
        )
        checked_info = self.response_parser(raw_info, kwargs)

        if not checked_info:  # "if object deleted"
            if id not in self.items:
                return False, str(id)
            old_info = self.items[id]
            self.update(id=id, value=old_info.value, TTL=999)
            info = self.result_parser(old_info.value)
            logger.debug(
                "object didn't exists, using old version",
                old_version=old_info,
                current_version=checked_info,
            )
            return True, info  # "use old info"

        self.update(id=id, value=checked_info, TTL=5)
        info = self.result_parser(checked_info)
        return True, info

    async def get(self, api: VKApi, id: int, as_raw: bool = False) -> Any:
        """Saving full object in internal cache and returns title (or json object)."""
        item = self.items.get(id)
        if item is None or item.TTL <= 0:
            try:
                status, temp = await self.update_info(api, id)
                if not status:
                    logger.exception(
                        "didn't got info",
                        id=id,
                        api_method=self.api_method,
                        parsed_args=self.api_args(id),
                        result=temp,
                    )
                    return str(id)
                logger.debug(
                    "got info",
                    id=id,
                    api_method=self.api_method,
                    parsed_args=self.api_args(id),
                    result=temp,
                )
                return temp
            except Exception:
                logger.exception(
                    "didn't got info - exception",
                    id=id,
                    api_method=self.api_method,
                    parsed_args=self.api_args(id),
                    exc_info=True,
                )
                return id
        self.update(id=id, value=item.value, TTL=item.TTL - 1)
        return self.result_parser(item.value) if not as_raw else item.value


class UserCache(CacheLambda):
    api_method: str = Field(default="users.get")

    def api_args(self, id: int):
        return {"user_ids": id}

    def result_parser(self, result):
        return " ".join(
            x for x in [result["first_name"], result["last_name"]] if x.strip()
        )


class GroupCache(CacheLambda):
    api_method: str = Field(default="groups.getById")

    def api_args(self, id: int):
        return {"group_ids": abs(id)}

    def result_parser(self, result):
        return result["name"]


class ChatCache(CacheLambda):
    api_method: str = Field(default="messages.getChatPreview")

    def api_args(self, id: int):
        return {"peer_id": id}

    def result_parser(self, result):
        return result["preview"]["title"]


class ConversationCache(CacheLambda):
    api_method: str = Field(default="messages.getConversationsById")

    def api_args(self, id: int):
        return {"peer_ids": id}

    def result_parser(self, result):
        return json.dumps(result)


class MessageCache(CacheLambda):
    api_method: str = Field(default="messages.getById")

    def api_args(self, id: int):
        return {"message_ids": id}

    def result_parser(self, result):
        return json.dumps(result)  # dump one object to json


class Caches(BaseModel):
    caches_file: pathlib.Path = Field(
        default_factory=lambda: pathlib.Path(__file__).parent.joinpath(
            "data",
            "cache_async_functions.pkl",
        ),
    )
    user_cache: UserCache
    """saving only title"""
    group_cache: GroupCache
    """saving only title"""
    chat_cache: ChatCache
    """saving only title"""
    conversation_cache: ConversationCache
    """saving conversation info as json string"""
    message_cache: MessageCache
    """saving messages as json string"""

    @classmethod
    def _create_new(cls):
        return cls(
            user_cache=UserCache(),
            group_cache=GroupCache(),
            chat_cache=ChatCache(),
            conversation_cache=ConversationCache(),
            message_cache=MessageCache(),
        )

    @classmethod
    def load_cache(cls):
        instance: Caches | None = getattr(Caches, "instance", None)
        if instance is not None:
            return instance
        tmp = cls._create_new()

        cache_file = tmp.caches_file
        if not cache_file.parent.exists():
            cache_file.parent.mkdir()
        if not cache_file.exists():
            cache_file.write_bytes(b"")

        raw = cache_file.read_bytes()
        if not raw:
            logger.info("cache not found")
            Caches.instance = tmp
            return tmp

        logger.debug(
            "Loading cache from file",
            cache_file=cache_file.relative_to(pathlib.Path().absolute()),
        )

        loaded = pickle.loads(raw)
        logger.debug(
            "Got cache from file",
            got_raw_len=len(raw),
        )

        try:
            obj = cls.model_validate(loaded)
        except Exception:
            logger.warning("Invalid cache, creating new...", exc_info=True)
            obj = cls._create_new()
            Caches.instance = obj
            logger.debug("Creating new cache")
            return obj

        logger.debug(
            "Got cache from file",
            # got_result=loaded,
            # cache_file=cache_file.relative_to(pathlib.Path().absolute()),
        )

        logger.info("got old cache")
        Caches.instance = obj
        return obj

    def save_cache(self) -> None:
        cache_file = self.caches_file
        logger.debug(
            "Dumping cache to Python object",
            cache_file=cache_file.relative_to(pathlib.Path().absolute()),
        )
        dumped = self.model_dump(
            mode="json",
            include={
                "items",
                "user_cache",
                "group_cache",
                "chat_cache",
                "conversation_cache",
                "message_cache",
            },
            # exclude_unset=True,
            # exclude_defaults=True,
            # exclude_none=True,
        )
        logger.debug(
            "Dumping cache to bytes",
            len_str_python_object=len(str(dumped)),
            cache_file=cache_file.relative_to(pathlib.Path().absolute()),
        )
        raw = pickle.dumps(dumped)
        logger.debug(
            "Saving cache to file",
            bytes_len=len(raw),
            cache_file=cache_file.relative_to(pathlib.Path().absolute()),
        )
        wrote_bytes = cache_file.write_bytes(raw)
        logger.debug(
            "Cache saved to file",
            wrote_bytes=wrote_bytes,
            cache_file=cache_file.relative_to(pathlib.Path().absolute()),
        )

    def __del__(self) -> None:
        self.save_cache()


class CacheMethods:
    api: VKApi
    cache: Caches

    def __init__(self, api: VKApi) -> None:
        self.api = api
        self.caches: Caches = Caches.load_cache()

    async def get_user(self, user_id: int):
        return await self.caches.user_cache.get(self.api, user_id)

    async def get_message(self, message_id: int):
        msg = await self.caches.message_cache.get(self.api, id=message_id)
        if not msg:
            return None

        try:
            return Message.model_validate_json(msg)
        except ValidationError:
            _status, msg = await self.caches.message_cache.update_info(
                self.api,
                id=message_id,
            )

        if not msg:
            return msg
        return Message.model_validate_json(msg)

    async def get_messages(
        self, message_ids: Sequence[int],
    ) -> list[Message | None]:
        raw_messages = [
            await self.caches.message_cache.get(api=self.api, id=message_id)
            for message_id in message_ids
        ]
        return [
            Message.model_validate_json(raw_message) if raw_message else None
            for raw_message in raw_messages
        ]

    async def get_chat(self, chat_id: int):
        return await self.caches.chat_cache.get(self.api, chat_id)

    async def get_group(self, group_id: int):
        return await self.caches.group_cache.get(self.api, group_id)

    async def get_conversation(self, peer_id: int) -> dict[str, Any] | int:
        json_conversation = await self.caches.conversation_cache.get(
            self.api, peer_id,
        )
        return json.loads(json_conversation)

    async def get_dialog(
        self,
        peer_id: int,
        dialog_type: Literal["chat", "user", "group"] | None = None,
    ):
        if isinstance(peer_id, Message):
            conversation_id = peer_id.peer_id
        elif isinstance(peer_id, int):
            conversation_id = peer_id
        else:
            msg = f"Provide only Message or integer, not {peer_id}!"
            raise TypeError(msg)

        if dialog_type:
            if dialog_type == "user":
                return await self.get_user(conversation_id)
            if dialog_type == "chat":
                return await self.get_chat(conversation_id)
            if dialog_type == "group":
                return await self.get_group(conversation_id)

        if conversation_id > 2000000000:
            conversation = await self.get_chat(conversation_id)
            logger.debug(
                "got dialog name",
                type="chat",
                peer_id=conversation_id,
                name=conversation,
            )
        elif conversation_id > 0:
            conversation = await self.get_user(conversation_id)
            logger.debug(
                "got dialog name",
                type="private_chat",
                peer_id=conversation_id,
                name=conversation,
            )
        else:
            conversation = await self.get_group(conversation_id)
            logger.debug(
                "got dialog name",
                type="group",
                peer_id=conversation_id,
                name=conversation,
            )

        return conversation


logger = getLogger(__name__)
logger = getLogger("loud." + __name__)
