from typing import Iterable, MutableMapping
from importlib import import_module
import importlib.util  # lookup to1 rich
import logging.handlers
import logging
import sys
import os

import structlog
import dotenv
# required packages: structlog, dotenv
# optional packages: rich (better exceptions render)
# install them via `python -m pip install structlog dotenv rich``


getLogger = get_logger = structlog.stdlib.get_logger

LOG_DIR = "logs"
LOG_FILE = "log.log"

d_debug = dotenv.get_key(".env", "IS_DEBUG")
d_loud = dotenv.get_key(".env", "IS_LOUD")

if "--debug" in sys.argv[1:]:
    IS_DEBUG = True
elif d_debug is None:
    IS_DEBUG = False
else:
    IS_DEBUG = bool(int(d_debug))

if "--loud" in sys.argv[1:]:
    IS_LOUD = True
elif d_loud is None:
    IS_LOUD = False
else:
    IS_LOUD = bool(int(d_loud))

LEVEL_INFO = logging.DEBUG if IS_DEBUG else logging.INFO
LEVEL_WARNING = logging.DEBUG if IS_DEBUG else logging.WARNING

LEVEL = LEVEL_INFO

LOUD_INFO = logging.DEBUG if IS_LOUD else logging.INFO
LOUD_WARNING = logging.DEBUG if IS_LOUD else logging.WARNING

STREAM_LEVEL = LEVEL
FILE_LEVEL = logging.WARNING
TEMPFILE_LEVEL = logging.DEBUG

if not os.path.exists(LOG_DIR):
    os.mkdir(LOG_DIR)


BASE_PATH = os.path.abspath(".")


def my_callsite_processor(
    include_filename=True,
    include_funcname=True,
    inclide_lineno=True,
    use_path_not_filename=True,
):
    def inner(logger, method_name: str, event_dict: MutableMapping):
        file_p: str = event_dict.pop("pathname", "")
        file_n: str = event_dict.pop("filename", "")
        func_n: str = event_dict.pop("func_name", "")
        line_n: int = event_dict.pop("lineno", "")

        array = []
        if include_filename and use_path_not_filename:
            array.append(file_p.removeprefix(BASE_PATH + os.sep))
        elif include_filename:
            array.append(file_n)
        if include_funcname:
            array.append(func_n)
        if inclide_lineno:
            array.append(str(line_n))
        args = tuple(array)
        event_dict["modline"] = "|" + ":".join(str(i) for i in args)
        return event_dict

    return inner


def remove_from_callsite_processor(blacklist: Iterable = ()):
    def inner(logger, method_name, event):
        if any(logger.name.startswith(x) for x in blacklist):
            event.pop("modline")
        return event

    return inner


structlog.configure(
    processors=[
        structlog.stdlib.filter_by_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.CallsiteParameterAdder(
            [
                structlog.processors.CallsiteParameter.PATHNAME,
                structlog.processors.CallsiteParameter.FILENAME,
                structlog.processors.CallsiteParameter.FUNC_NAME,
                structlog.processors.CallsiteParameter.LINENO,
            ],
        ),
        my_callsite_processor(include_funcname=False),
        remove_from_callsite_processor(
            [
                "aiogram",
                "pyrogram",
                "__main__",
                "utils.my_patches",
            ]
        ),
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.UnicodeDecoder(),
        structlog.processors.StackInfoRenderer(),
        structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
    ],
    logger_factory=structlog.stdlib.LoggerFactory(),
    cache_logger_on_first_use=True,
)


stream_processors = [
    structlog.stdlib.ProcessorFormatter.remove_processors_meta,
    structlog.dev.ConsoleRenderer(),
]

rich = importlib.util.find_spec("rich")
if not rich:
    print(
        "Package `rich` is not found, stream/console formatter will use usual ExceptionRenderer"
    )
    stream_processors.insert(0, structlog.processors.ExceptionRenderer())


stream_formatter = structlog.stdlib.ProcessorFormatter(
    processors=stream_processors,
)

file_formatter = structlog.stdlib.ProcessorFormatter(
    processors=[
        structlog.processors.ExceptionRenderer(
            structlog.tracebacks.ExceptionDictTransformer(
                locals_max_string=None,  # pyright: ignore[reportArgumentType]
                locals_max_length=None,  # pyright: ignore[reportArgumentType]
                suppress=(import_module("asyncio"),),
            )
        ),
        structlog.stdlib.ProcessorFormatter.remove_processors_meta,
        structlog.processors.JSONRenderer(
            ensure_ascii=False, indent=2, sort_keys=True
        ),
    ],
)

stream_handler = logging.StreamHandler()
file_handler = logging.handlers.TimedRotatingFileHandler(
    LOG_DIR + os.sep + LOG_FILE, encoding="utf-8", when="w0"
)
tempfile_handler = logging.FileHandler(
    LOG_DIR + os.sep + "temp" + LOG_FILE, encoding="utf-8", mode="w"
)

stream_handler.setFormatter(stream_formatter)
file_handler.setFormatter(file_formatter)
tempfile_handler.setFormatter(file_formatter)

stream_handler.setLevel(STREAM_LEVEL)
file_handler.setLevel(FILE_LEVEL)
tempfile_handler.setLevel(TEMPFILE_LEVEL)

root_logger = logging.getLogger()
root_logger.setLevel(logging.DEBUG)
root_logger.addHandler(stream_handler)
root_logger.addHandler(file_handler)
root_logger.addHandler(tempfile_handler)
root_logger = structlog.wrap_logger(root_logger)

logger = structlog.get_logger(__name__)

logger.info(
    "Logging module loaded",
    custom_level=LEVEL,
    is_debug=IS_DEBUG,
    is_loud=IS_LOUD,
)

MUTE_DICT = {
    "asyncio": LOUD_WARNING,
    "httpcore": LOUD_WARNING,
    "html": logging.DEBUG,
    "urllib3": LOUD_WARNING,
    "httpx": LOUD_WARNING,
    "aiosqlite": logging.INFO,
    "pyrogram": logging.ERROR,
    "pyrogram.session": logging.WARNING,
    "pyrogram.crypto": logging.WARNING,
    "pyrogram.connection": logging.WARNING,
    "pyrogram.dispatcher": logging.WARNING,
    "bots": logging.DEBUG,
    "bots.vk_bot.my_async_functions": LOUD_INFO,
    "bots.vk_bot.utils": LOUD_INFO,
    "loud.utils": LOUD_INFO,
    "utils": logging.DEBUG,
    "handlers": LEVEL_WARNING,
    "utils.my_patches": LOUD_INFO,
    "utils.my_decorators": LOUD_INFO,
    "utils.config.my_types": LOUD_INFO,
    "utils.config.my_things": LOUD_INFO,
}

for name, level in MUTE_DICT.items():
    logging.getLogger(name).setLevel(level)
