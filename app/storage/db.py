from pathlib import Path

import aiosqlite

from app.storage.models import SCHEMA

DB_PATH = Path(__file__).resolve().parents[2] / "data" / "router.db"
HISTORY_LIMIT = 10  # сколько последних сообщений подставляем в контекст


class Storage:
    def __init__(self, path: Path = DB_PATH):
        self.path = path
        self._db = None

    async def init(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._db = await aiosqlite.connect(self.path)
        await self._db.executescript(SCHEMA)
        await self._db.commit()

    async def close(self):
        if self._db:
            await self._db.close()

    async def add_message(self, user_id: int, role: str, content: str):
        await self._db.execute(
            "INSERT INTO messages (user_id, role, content) VALUES (?, ?, ?)",
            (user_id, role, content),
        )
        await self._db.commit()

    async def history(self, user_id: int, limit: int = HISTORY_LIMIT):
        cur = await self._db.execute(
            "SELECT role, content FROM messages WHERE user_id=? "
            "ORDER BY id DESC LIMIT ?",
            (user_id, limit),
        )
        rows = await cur.fetchall()
        await cur.close()
        return [{"role": r, "content": c} for r, c in reversed(rows)]

    async def reset(self, user_id: int):
        await self._db.execute("DELETE FROM messages WHERE user_id=?", (user_id,))
        await self._db.commit()

    async def log_call(self, user_id, provider, model, status, ms):
        await self._db.execute(
            "INSERT INTO calls (user_id, provider, model, status, ms) "
            "VALUES (?, ?, ?, ?, ?)",
            (user_id, provider, model, status, ms),
        )
        await self._db.commit()

    async def stats(self):
        cur = await self._db.execute(
            "SELECT provider, model, COUNT(*), SUM(status<>'ok'), AVG(ms) "
            "FROM calls GROUP BY provider, model ORDER BY provider, model"
        )
        rows = await cur.fetchall()
        await cur.close()
        return rows