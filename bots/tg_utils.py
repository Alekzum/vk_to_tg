from io import BytesIO
from html import escape

from utils.my_logging import getLogger

from .interface import MyTelegram


async def send_to_tg(
    tg_client: MyTelegram,
    text: str,
    chat_id: int | None = None,
    block_size=4000,
):
    logger.debug(f"{text}")
    chat_id = chat_id or tg_client.chat_id

    if len(text) > block_size:
        current_file = BytesIO(text.encode("utf-8"))
        current_file.name = "big_message.txt"

        await tg_client.tg.send_document(
            chat_id=chat_id,
            document=current_file,
            caption="Часть содержимого файла: <blockquote expandable><code>"
            f"{text[:256]}</code>...</blockquote>",
        )
    blocks = [
        text[block_size * i : block_size * (i + 1)]
        for i in range(0, (len(text) // block_size) + 1)
    ]

    for block in blocks:
        await tg_client.tg.send_message(
            chat_id=chat_id,
            text=f"<blockquote expandable><code>{escape(block)}</code></blockquote>",
        )


logger = getLogger(__name__)
