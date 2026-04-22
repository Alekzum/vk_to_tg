from .telegram_bot.classes import MyTelegram
from utils.my_logging import getLogger
from io import BytesIO
from html import escape


async def send_to_tg(
    tgClient: MyTelegram, text: str, chat_id: int | None = None, block_size=4000
):
    logger.debug(f"{text}")
    chat_id = chat_id or tgClient.chat_id

    if len(text) > block_size:
        current_file = BytesIO(text.encode("utf-8"))
        current_file.name = "big_message.txt"

        await tgClient.tg.send_document(
            chat_id=chat_id,
            document=current_file,
            caption=f"Часть содержимого файла: <blockquote expandable><code>{text[:256]}</code>...</blockquote>",
        )
    blocks = [
        text[block_size * i : block_size * (i + 1)]
        for i in range(0, (len(text) // block_size) + 1)
    ]

    for block in blocks:
        await tgClient.tg.send_message(
            chat_id=chat_id,
            text=f"<blockquote expandable><code>{escape(block)}</code></blockquote>",
        )


logger = getLogger(__name__)
