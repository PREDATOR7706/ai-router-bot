from aiogram import Router, F
from aiogram.enums import ChatAction
from aiogram.filters import CommandStart, Command
from aiogram.types import Message

router = Router()
core = None      # центральный агент, подставляется в main.py
storage = None   # база данных, подставляется в main.py


def split_text(text: str, limit: int = 4000) -> list:
    parts = []
    while len(text) > limit:
        cut = text.rfind("\n", 0, limit)
        if cut < limit // 2:
            cut = limit
        parts.append(text[:cut])
        text = text[cut:].lstrip("\n")
    parts.append(text)
    return parts


@router.message(CommandStart())
async def cmd_start(message: Message):
    await message.answer(
        "Привет! Я центральный агент-маршрутизатор.\n"
        "Напиши вопрос — я выберу бесплатную нейросеть, а при проблемах "
        "переключусь на другую. Я помню контекст диалога.\n\n"
        "/providers — список моделей и лимиты\n"
        "/stats — статистика вызовов и ошибок\n"
        "/reset — забыть контекст диалога"
    )


@router.message(Command("providers"))
async def cmd_providers(message: Message):
    for part in split_text(core.status()):
        await message.answer(part)


@router.message(Command("stats"))
async def cmd_stats(message: Message):
    rows = await storage.stats()
    if not rows:
        await message.answer("Статистики пока нет — задай боту пару вопросов.")
        return
    lines = ["Статистика вызовов:"]
    total = errs = 0
    for provider, model, n, e, avg in rows:
        e = e or 0
        total += n
        errs += e
        pct = round(100 * e / n) if n else 0
        lines.append(f"• {provider}/{model}\n  вызовов: {n} | неудач: {e} ({pct}%) | "
                     f"среднее время: {int(avg or 0)} мс")
    lines.append(f"\nИтого: {total} вызовов, {errs} неудач")
    for part in split_text("\n".join(lines)):
        await message.answer(part)


@router.message(Command("reset"))
async def cmd_reset(message: Message):
    await storage.reset(message.from_user.id)
    await message.answer("Контекст диалога очищен. Начинаем с чистого листа.")


@router.message(F.text)
async def on_text(message: Message):
    uid = message.from_user.id
    await message.bot.send_chat_action(chat_id=message.chat.id,
                                       action=ChatAction.TYPING)
    history = await storage.history(uid)
    await storage.add_message(uid, "user", message.text)
    try:
        text, used = await core.answer(message.text, uid, history)
    except Exception as e:
        await message.answer("⚠️ Не удалось получить ответ.\n\n" + str(e)[:1500])
        return
    await storage.add_message(uid, "assistant", text)
    parts = split_text(text)
    for i, part in enumerate(parts):
        footer = f"\n\n🤖 Ответила: {used}" if i == len(parts) - 1 else ""
        await message.answer(part + footer)