import asyncio
import html
import logging
import os
import random
from typing import Optional

from aiogram import Bot, Dispatcher, F, Router
from aiogram.enums import ChatType
from aiogram.filters import Command, CommandStart
from aiogram.types import Message, BotCommand
from dotenv import load_dotenv

from .config_store import ConfigStore
from .phrases import PHRASES

MAX_TEXT_LEN = 4096

router = Router()
store = ConfigStore()

# Will be filled in main() after load_dotenv
ADMIN_ID: Optional[int] = None


def _is_global_admin(user_id: Optional[int]) -> bool:
    return ADMIN_ID is not None and user_id == ADMIN_ID


async def _is_admin(bot: Bot, chat_id: int, user_id: int) -> bool:
    try:
        member = await bot.get_chat_member(chat_id, user_id)
        return getattr(member, "status", None) in {"administrator", "creator", "owner"}
    except Exception:
        return False


def format_anon_text(user_text: str) -> str:
    # Escape HTML and italicize only the user's quote, keep prefix normal
    safe = html.escape(user_text)
    # Trim to Telegram limit, leave room for prefix and markup (~100 chars buffer)
    if len(safe) > MAX_TEXT_LEN - 100:
        safe = safe[: MAX_TEXT_LEN - 100] + "…"
    prefix = random.choice(PHRASES)
    return f"{prefix}: <i>{safe}</i>"


@router.message(CommandStart())
async def cmd_start(message: Message, bot: Bot):
    # В топике форума просим использовать новую команду активации
    if message.chat.type in {ChatType.SUPERGROUP, ChatType.GROUP} and message.message_thread_id:
        await message.reply("Для привязки используйте команду /active_secret прямо в этом топике. Команду может отправить только администратор чата.")
        return

    # Otherwise — DM help or non-topic group
    if message.chat.type == ChatType.PRIVATE:
        await message.answer(
            "Привет! Я — Анонимастрик.\n"
            "Я анонимно опубликую ваше сообщение в топике Секретики.\n"
            "Будьте уважительны друг к другу 🫶.\n\n"
            "Просто отправьте мне текст — остальное сделаю я."
        )
    else:
        await message.reply("Чтобы привязать конкретный топик, пришлите /active_secret прямо в нём (внутри темы форума).")


@router.message(Command("where"))
async def cmd_where(message: Message):
    target = store.load_target()
    if not target:
        await message.reply("Назначение ещё не настроено. Отправьте /active_secret в нужном топике.")
        return
    where = f"chat_id={target.chat_id}, thread_id={target.thread_id}"
    await message.reply(f"Сейчас анонимки шлются сюда: {where}")


@router.message(Command("phrases"))
async def cmd_phrases(message: Message):
    lines = "\n".join(f"- {p}" for p in PHRASES)
    await message.reply(f"Вот мои префиксы:\n{lines}")


@router.message(Command("reset"))
async def cmd_reset(message: Message, bot: Bot):
    if message.chat.type not in {ChatType.SUPERGROUP, ChatType.GROUP}:
        await message.reply("Эту команду нужно отправлять в том топике, где хотите отключить привязку.")
        return
    if not await _is_admin(bot, message.chat.id, message.from_user.id):
        await message.reply("Команда доступна только администраторам чата.")
        return
    store.clear()
    await message.reply("Привязка сброшена. Отправьте /active_secret в нужном топике, чтобы привязать заново.")


@router.message(F.chat.type == ChatType.PRIVATE, F.text)
async def dm_text(message: Message, bot: Bot):
    target = store.load_target()
    if not target:
        await message.answer("Я ещё не привязан к топику. Попросите админа отправить /active_secret в нужной теме.")
        return
    text = (message.text or "").strip()
    if not text:
        await message.answer("Пришлите, пожалуйста, текстовое сообщение.")
        return

    payload = format_anon_text(text)
    try:
        await bot.send_message(chat_id=target.chat_id, message_thread_id=target.thread_id, text=payload, parse_mode="HTML")
        await message.answer("Отправлено анонимно! 📨")
    except Exception as e:
        logging.exception("Failed to send anonymous message")
        await message.answer("Не удалось отправить сообщение. Проверьте, что я в чате и имею право писать в этот топик.")


@router.message(Command("active_secret"))
async def cmd_active_secret(message: Message, bot: Bot):
    # Команда активации/привязки топика — только из форума и только для админов
    if message.chat.type not in {ChatType.SUPERGROUP, ChatType.GROUP} or not message.message_thread_id:
        await message.reply("Эту команду нужно отправлять прямо в нужной теме форума (топике) группового чата.")
        return
    if not await _is_admin(bot, message.chat.id, message.from_user.id):
        await message.reply("Только администратор чата может привязать топик. Попросите админа отправить /active_secret здесь.")
        return
    store.save_target(chat_id=message.chat.id, thread_id=message.message_thread_id)
    await message.reply("Готово! Теперь я буду анонимно публиковать сообщения сюда из лички. ✨")


async def on_startup(bot: Bot):
    commands = [
        BotCommand(command="active_secret", description="Привязать топик (в теме, для админов)"),
        BotCommand(command="start", description="Помощь (в личке)"),
        BotCommand(command="where", description="Показать текущую привязку"),
        BotCommand(command="phrases", description="Список фраз‑префиксов"),
        BotCommand(command="reset", description="Сбросить привязку (в теме, для админов)"),
    ]
    await bot.set_my_commands(commands)


async def main():
    load_dotenv()
    token = os.getenv("BOT_TOKEN")
    if not token:
        raise RuntimeError("Не задан BOT_TOKEN в окружении или .env")

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s — %(message)s")

    bot = Bot(token=token)
    dp = Dispatcher()
    dp.include_router(router)
    await on_startup(bot)

    # Start long-polling
    await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())


if __name__ == "__main__":
    asyncio.run(main())
