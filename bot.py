
import asyncio
import os
import aiosqlite

from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.types import Message

TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")

if not TOKEN:
    raise RuntimeError("Не задан TELEGRAM_BOT_TOKEN")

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
        "установка стиральной машины",
        "подключить стиральную",
        "установка посудомойки",
        "установить плиту",
        "подключить духовку",
        "установка техники"
    ],
    "Ремонт кондиционеров": [
        "ремонт кондиционера",
        "не работает кондиционер",
        "заправка кондиционера",
        "установка кондиционера"
    ]
}

REQUEST_WORDS = [
    "нужен", "нужна", "ищу", "посоветуйте",
    "подскажите", "кто может", "требуется",
    "срочно", "помогите найти"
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
        "📍 География: Москва и Подмосковье.\n"
        "⚡ Уведомления о новых заявках.\n\n"
        "Добавляй бота в группы с разрешения администратора.\n"
        "В группе администратор может задать район:\n"
        "/setarea Лобня"
    )


@dp.message(Command("setarea"))
async def set_area(message: Message):
    if message.chat.type == "private":
        await message.answer(
            "Эту команду нужно выполнить в группе."
        )
        return

    if message.from_user is None:
        return

    member = await bot.get_chat_member(
        message.chat.id,
        message.from_user.id
    )

    if member.status not in ("administrator", "creator"):
        await message.answer(
            "Команду может выполнить только администратор."
        )
        return

    area = message.text.replace("/setarea", "", 1).strip()

    if not area:
        await message.answer(
            "Пример: /setarea Лобня"
        )
        return

    async with aiosqlite.connect(DB) as db:
        await db.execute(
            "INSERT OR REPLACE INTO groups_config VALUES (?, ?)",
            (message.chat.id, area)
        )
        await db.commit()

    await message.answer(
        f"✅ Район группы установлен: {area}"
    )


def find_service(text):
    text = text.lower()

    for service, words in SERVICES.items():
        if any(word in text for word in words):
            return service

    return None


def is_request(text):
    text = text.lower()
    return any(word in text for word in REQUEST_WORDS)


@dp.message(F.chat.type.in_({"group", "supergroup"}))
async def scan_group(message: Message):

    if not message.text or message.from_user is None:
        return

    if message.from_user.is_bot:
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

    if message.chat.username:
        source = (
            f"https://t.me/{message.chat.username}/"
            f"{message.message_id}"
        )
    else:
        source = "Открой исходную группу в Telegram"

    alert = (
        "🚨 НОВАЯ ЗАЯВКА!\n\n"
        f"🛠 Услуга: {service}\n"
        f"📍 Район: {area}\n"
        f"👥 Группа: {message.chat.title}\n\n"
        f"💬 Сообщение:\n{text[:1200]}\n\n"
        f"🔗 Источник: {source}"
    )

    for user in users:
        try:
            await bot.send_message(
                chat_id=user[0],
                text=alert
            )
        except Exception as error:
            print(f"Ошибка отправки {user[0]}: {error}")


async def main():
    await init_db()

    print("LOB NYA LEADS AI STARTED")

    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())

