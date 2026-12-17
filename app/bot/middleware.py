from aiogram import BaseMiddleware
from app.config import settings


class WhitelistMiddleware(BaseMiddleware):
    """Пускаем только владельца. Чужих молча игнорируем (N5 из ТЗ)."""

    async def __call__(self, handler, event, data):
        user = data.get("event_from_user")
        if user is None or user.id != settings.ALLOWED_USER_ID:
            return
        return await handler(event, data)