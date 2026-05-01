import json
from abc import abstractmethod
from typing import Callable, Sequence, Literal, Any, overload
import pathlib
import pickle

from pydantic import BaseModel, Field, ValidationError

from .vk_api import VKApi
from .classes import Message
from ..my_logging import getLogger


class CacheItem(BaseModel):
    value: Any
    TTL: int = 5


class MemoryCache(BaseModel):
    items: dict[int, CacheItem] = Field(default_factory=lambda: {})

    @abstractmethod
    def update(self, id: int, value: Any) -> None: ...
    @abstractmethod
    async def get(self, api: VKApi, id: int) -> str: ...
    @abstractmethod
    async def update_info(self, api: VKApi, id: int) -> tuple[bool, str]: ...


class MemoriesCache(BaseModel):
    items: dict[int, CacheItem] = Field(default_factory=lambda: {})

    @abstractmethod
    def update(self, id: int, value: Any) -> None: ...
    @abstractmethod
    async def get(self, api: VKApi, ids: Sequence[int]) -> Sequence[str]: ...
    @abstractmethod
    async def update_info(
        self, api: VKApi, ids: Sequence[int]
    ) -> Sequence[str]: ...


class CacheLambda(MemoryCache):
    api_method: str
    api_args: Callable[[int], dict[str, Any]]
    result_parser: Callable[[dict[str, Any]], str]

    def update(self, id: int, value: str, TTL=5) -> None:
        self.items[id] = CacheItem(value=value, TTL=TTL)

    async def update_info(
        self, api: VKApi, id: int, _return=False
    ) -> tuple[bool, str]:
        """Saving full object in internal cache and returns title"""
        kwargs = self.api_args(id)
        try:
            raw_info: (
                dict[str, Any] | list[Any]
            ) = await api.api.get_api()._vk.method(
                self.api_method, values=kwargs
            )
            logger.debug(
                "update info",
                api_method=self.api_method,
                id=id,
                raw_info=raw_info,
            )

            if isinstance(raw_info, dict):
                prepared_info: list[Any] | Any = raw_info["items"]
            else:
                prepared_info: list[Any] | Any = raw_info

            checked_info = (
                prepared_info[0]
                if isinstance(prepared_info, list)
                else prepared_info
            )
            self.update(id=id, value=checked_info, TTL=5)
            info = self.result_parser(checked_info)
            return True, info
        except Exception as ex_:
            ex = ex_

        if _return:
            # logger.warning(f"{id=}, {self.api_method=}, {self.api_args(id)=}, {ex=}")
            info = str(id)
            return False, info

        if abs(id) == id:
            info = str(id)
            return False, info

        status, temp = await self.update_info(api, abs(id), _return=True)

        if status:
            return True, temp
        else:
            logger.warning(
                "didn't updated info",
                id=id,
                api_method=self.api_method,
                parsed_args=self.api_args(id),
                exc_info=ex,
            )
            info = str(id)
            return False, info

    async def get(self, api: VKApi, id: int, as_raw: bool = False) -> str:
        """Saving full object in internal cache and returns title"""
        item = self.items.get(id)
        if item is None or item.TTL <= 0:
            try:
                status, temp = await self.update_info(api, id)
                logger.debug(
                    f"{id=}, {self.api_method=}, {self.api_args(id)=}, {temp=}"
                )
                return temp
            except Exception as ex:
                logger.error(
                    "didn't got info",
                    id=id,
                    api_method=self.api_method,
                    parsed_args=self.api_args(id),
                    exc_info=ex,
                )
                raise ex
        self.update(id=id, value=item.value, TTL=item.TTL - 1)
        return self.result_parser(item.value)


class Caches(BaseModel):
    caches_file: pathlib.Path = Field(
        default_factory=lambda: pathlib.Path(__file__).parent.joinpath(
            "data", "cache_async_functions.pkl"
        )
    )
    user_cache: CacheLambda
    group_cache: CacheLambda
    chat_cache: CacheLambda
    conversation_cache: CacheLambda
    message_cache: CacheLambda

    @classmethod
    def _create_new(cls):
        return cls(
            user_cache=CacheLambda(
                items={},
                api_method="users.get",
                api_args=lambda id: {"user_ids": id},
                result_parser=lambda d: " ".join(
                    x for x in [d["first_name"], d["last_name"]] if x.strip()
                ),
            ),
            group_cache=CacheLambda(
                items={},
                api_method="groups.getById",
                api_args=lambda id: {"group_ids": abs(id)},
                result_parser=lambda d: d["name"],
            ),
            chat_cache=CacheLambda(
                items={},
                api_method="messages.getChatPreview",
                api_args=lambda id: {"peer_id": id},
                result_parser=lambda d: d["preview"]["title"],
            ),
            conversation_cache=CacheLambda(
                items={},
                api_method="messages.getConversationsById",
                api_args=lambda id: {"peer_ids": id},
                result_parser=lambda d: json.dumps(d),
            ),
            message_cache=CacheLambda(
                items={},
                api_method="messages.getById",
                api_args=lambda id: {"message_ids": id},
                result_parser=lambda d: json.dumps(d),
            ),
        )

    @classmethod
    def load_cache(cls):
        if getattr(Caches, "instance", None) is not None:
            return getattr(Caches, "instance")
        tmp = cls._create_new()

        cache_file = tmp.caches_file
        if not cache_file.parent.exists():
            cache_file.parent.mkdir()
        if not cache_file.exists():
            cache_file.write_bytes(b"")

        raw = cache_file.read_bytes()
        if not raw:
            setattr(Caches, "instance", tmp)
            return tmp

        obj = pickle.loads(raw)
        setattr(Caches, "instance", obj)
        return obj

    def save_cache(self):
        cache_file = self.caches_file
        raw = pickle.dumps(self)
        cache_file.write_bytes(raw)

    def __del__(self):
        self.save_cache()


class CacheMethods:
    api: VKApi
    cache: Caches

    def __init__(self, api: VKApi):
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
            status, msg = await self.caches.message_cache.update_info(
                self.api, id=message_id
            )
            return Message.model_validate_json(msg)

    # async def get_messages(
    #     self, message_ids: Sequence[int]
    # ) -> list[Message | None]:
    #     msgs = [
    #         await self.caches.message_cache.get(api=self.api, id=msg_id)
    #         for msg_id in message_ids
    #     ]
    #     return [
    #         Message.model_validate_json(msg) if msg is not None else None
    #         for msg in msgs
    #     ]

    async def get_chat(self, chat_id: int):
        return await self.caches.chat_cache.get(self.api, chat_id)

    async def get_group(self, group_id: int):
        return await self.caches.group_cache.get(self.api, group_id)

    async def get_conversation(self, peer_id: int) -> dict[str, Any] | int:
        json_conversation = await self.caches.conversation_cache.get(
            self.api, peer_id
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
            raise TypeError(f"Provide only Message or integer, not {peer_id}!")

        if dialog_type:
            if dialog_type == "user":
                return await self.get_user(conversation_id)
            elif dialog_type == "chat":
                return await self.get_chat(conversation_id)
            elif dialog_type == "group":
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
