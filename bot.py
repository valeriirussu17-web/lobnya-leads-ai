
import asyncio
import os
import re
import aiosqlite

from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.types import Message
from dotenv import load_dotenv

load_dotenv()

TOKEN = os.getenv("BOT_TOKEN")
if not TOKEN:
    raise RuntimeError("Не задан BOT_TOKEN")

bot = Bot(token=TOKEN)
dp = Dispatcher()

DB = "leads.db"

SERVICES = {
    "Муж на час": [
        "муж на час", "мастер на час", "мастер по дому",
        "мелкий ремонт", "повесить полку", "собрать мебель"
    ],
    "Электрика": [
        "электрик", "розетка", "проводка", "выключатель",
        "электромонтаж", "люстра"
    ],
    "Сантехника": [
        "сантехник", "смеситель", "кран", "унитаз",
        "протекает", "трубы"
    ],
    "Сборка мебели": [
        "сборка мебели", "собрать шкаф", "собрать кровать",
        "сборщик мебели", "сборка кухни"
    ],
    "Установка бытовой техники": [
        "установка стиральной машины", "подключить стиральную",
        "установка посудомойки", "установить плиту",
        "подключить духовку", "установка техники"
    ],
    "Ремонт кондиционеров": [
        "ремонт кондиционера", "не работает кондиционер",
        "заправка кондиционера", "установка кондиционера"
    ]
}

CITIES = [
    "лобня", "долгопрудный", "химки", "мытищи",
    "зеленоград", "дмитров", "пушкино", "королёв",
    "королев", "москва", "балашиха"
]

async def init_db():
    async with aiosqlite.connect(DB) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                chat_id INTEGER PRIMARY KEY
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS groups_config (
                chat_id INTEGER PRIMARY KEY,
                area TEXT
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS seen (
                chat_id INTEGER,
                message_id INTEGER,
                PRIMARY KEY (chat_id, message_id)
            )
        """)
        await db.commit()

@dp.message(CommandStart())
async def start(message: Message):
    async with aiosqlite.connect(DB) as db:
        await db.execute(
            "INSERT OR IGNORE INTO users VALUES (?)",
            (message.chat.id,)
        )
        await db.commit()

    await message.answer(
        "🔎 LOBNYA LEADS AI запущен!\n\n"
        "География: Москва и Подмосковье.\n"
        "Уведомления: мгновенные.\n\n"
        "Добавляй меня в группы с разрешения администратора.\n"
        "В группе администратор может задать район командой:\n"
        "/setarea Лобня"
    )

@dp.message(Command("setarea"))
async def set_area(message: Message):
    if message.chat.type == "private":
        await message.answer("Эту команду нужно выполнить в группе.")
        return

    member = await bot.get_chat_member(
        message.chat.id, message.from_user.id
    )
    if member.status not in ("administrator", "creator"):
        await message.answer("Команду может выполнить только администратор группы.")
        return

    area = message.text.replace("/setarea", "", 1).strip()
    if not area:
        await message.answer("Пример: /setarea Лобня")
        return

    async with aiosqlite.connect(DB) as db:
        await db.execute(
            "INSERT OR REPLACE INTO groups_config VALUES (?, ?)",
            (message.chat.id, area)
        )
        await db.commit()

    await message.answer(f"✅ Район группы установлен: {area}")

def find_service(text):
    text = text.lower()
    for service, words in SERVICES.items():
        if any(word in text for word in words):
            return service
    return None

def is_request(text):
    words = [
        "нужен", "нужна", "ищу", "посоветуйте",
        "подскажите", "кто может", "требуется",
        "срочно", "помогите найти"
    ]
    text = text.lower()
    return any(word in text for word in words)

@dp.message(F.chat.type.in_({"group", "supergroup"}))
async def scan_group(message: Message):
    if not message.text or message.from_user is None:
        return

    text = message.text.strip()
    if len(text) < 10:
        return

    service = find_service(text)
    if not service or not is_request(text):
        return

    async with aiosqlite.connect(DB) as db:
        cursor = await db.execute(
            "SELECT area FROM groups_config WHERE chat_id = ?",
            (message.chat.id,)
        )
        row = await cursor.fetchone()

        if not row:
            return

        cursor = await db.execute(
            "SELECT chat_id FROM users"
        )
        users = await cursor.fetchall()

        try:
            await db.execute(
                "INSERT INTO seen VALUES (?, ?)",
                (message.chat.id, message.message_id)
            )
        except aiosqlite.IntegrityError:
            return

        await db.commit()

    area = row[0]
    source = (
        f"https://t.me/{message.chat.username}/{message.message_id}"
        if message.chat.username else "Открой исходную группу в Telegram"
    )

    alert = (
        "🚨 НОВАЯ ЗАЯВКА\n\n"
        f"🛠 Услуга: {service}\n"
        f"📍 Район группы: {area}\n"
        f"👥 Источник: {message.chat.title}\n\n"
        f"💬 Сообщение:\n{text[:1200]}\n\n"
        f"🔗 {source}"
    )

    for user in users:
        try:
            await bot.send_message(user[0], alert)
        except Exception:
            pass

async def main():
    await init_db()
    print("LOBNYA LEADS AI started")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
