import asyncio
import time
from collections import deque

import yaml

from app.config import settings
from app.core.classifier import classify
from app.core.evaluator import evaluate
from app.providers.base import OpenAICompatibleProvider, ProviderError

COOLDOWN_SECONDS = 60  # пауза модели после 429


class Quota:
    """Счётчик лимитов: запросов в минуту (RPM) и в сутки (RPD), скользящее окно."""

    def __init__(self, rpm: int, rpd: int):
        self.rpm = rpm or 0
        self.rpd = rpd or 0
        self.minute = deque()
        self.day = deque()

    def _clean(self, now):
        while self.minute and now - self.minute[0] > 60:
            self.minute.popleft()
        while self.day and now - self.day[0] > 86400:
            self.day.popleft()

    def allow(self, now) -> bool:
        self._clean(now)
        if self.rpm and len(self.minute) >= self.rpm:
            return False
        if self.rpd and len(self.day) >= self.rpd:
            return False
        return True

    def record(self, now):
        self.minute.append(now)
        self.day.append(now)

    def left(self, now):
        self._clean(now)
        m = self.rpm - len(self.minute) if self.rpm else "без лимита"
        d = self.rpd - len(self.day) if self.rpd else "без лимита"
        return m, d


class CentralRouter:
    """Центральный агент: классификация -> квоты -> (агрегация | цепочка) -> оценка качества."""

    def __init__(self, storage):
        self.storage = storage
        cfg = yaml.safe_load(settings.PROVIDERS_FILE.read_text(encoding="utf-8"))
        self.aggregate = cfg.get("aggregate", {})
        self.providers = {}
        self.executors = []
        for name, pcfg in cfg["providers"].items():
            if not pcfg.get("enabled", True):
                print(f"[router] {name}: выключен в конфиге")
                continue
            provider = OpenAICompatibleProvider(name, pcfg)
            self.providers[name] = provider
            if provider.api_key_env and not provider.api_key:
                print(f"[router] {name}: нет ключа {provider.api_key_env} в .env — пропущен")
                continue
            limits = pcfg.get("rate_limit", {})
            for model in pcfg.get("models", []):
                self.executors.append({
                    "provider": provider,
                    "model": model,
                    "priority": pcfg.get("priority", 99),
                    "task_types": pcfg.get("task_types", ["text"]),
                    "quota": Quota(limits.get("rpm", 0), limits.get("rpd", 0)),
                })
        self.executors.sort(key=lambda e: e["priority"])
        self.cooldown_until = {}
        print(f"[router] активных исполнителей: {len(self.executors)}")

    @staticmethod
    def _key(e):
        return f'{e["provider"].name}/{e["model"]}'

    def status(self) -> str:
        now = time.time()
        lines = ["Провайдеры и модели:"]
        for e in self.executors:
            key = self._key(e)
            cd = self.cooldown_until.get(key, 0) - now
            m, d = e["quota"].left(now)
            state = f"пауза {int(cd)}с" if cd > 0 else "готов"
            lines.append(f"• {key}\n  статус: {state} | осталось за минуту: {m} | за сутки: {d}")
        if len(lines) == 1:
            lines.append("(нет активных — проверь ключи в .env)")
        return "\n".join(lines)

    async def _try(self, e, messages, user_id, task):
        """Один вызов исполнителя: квоты, лог, оценка качества. Возвращает (текст|None, инфо)."""
        key = self._key(e)
        now = time.time()
        if self.cooldown_until.get(key, 0) > now:
            return None, f"{key}: на паузе после лимита"
        if not e["quota"].allow(now):
            return None, f"{key}: квота RPM/RPD исчерпана"
        e["quota"].record(now)
        t0 = time.monotonic()
        try:
            text = await e["provider"].chat(e["model"], messages)
        except ProviderError as err:
            ms = int((time.monotonic() - t0) * 1000)
            await self.storage.log_call(user_id, e["provider"].name, e["model"], "error", ms)
            if err.status == 429:
                self.cooldown_until[key] = time.time() + COOLDOWN_SECONDS
            return None, f"{key}: {err}"
        ms = int((time.monotonic() - t0) * 1000)
        if not text:
            await self.storage.log_call(user_id, e["provider"].name, e["model"], "error", ms)
            return None, f"{key}: пустой ответ"
        good, reason = evaluate(text, task)
        if not good:
            await self.storage.log_call(user_id, e["provider"].name, e["model"], "bad", ms)
            return None, f"{key}: качество: {reason}"
        await self.storage.log_call(user_id, e["provider"].name, e["model"], "ok", ms)
        return text, key

    async def _synthesize(self, user_text, good, user_id):
        pname = self.aggregate.get("synth_provider", "openrouter")
        model = self.aggregate.get("synth_model", "openrouter/free")
        provider = self.providers.get(pname)
        if not provider:
            return None, None
        body = "\n\n".join(f"Ответ {i+1} ({k}):\n{t}" for i, (t, k) in enumerate(good))
        messages = [
            {"role": "system",
             "content": "Ты редактор-синтезатор. Объедини ответы разных моделей в один связный "
                        "итоговый ответ на языке пользователя. Убери повторы и противоречия, сохрани факты."},
            {"role": "user",
             "content": f"Вопрос: {user_text}\n\n{body}\n\nДай один итоговый ответ."},
        ]
        t0 = time.monotonic()
        try:
            text = await provider.chat(model, messages)
        except ProviderError:
            return None, None
        ms = int((time.monotonic() - t0) * 1000)
        if not text:
            return None, None
        await self.storage.log_call(user_id, pname, model, "ok", ms)
        return text, f"{pname}/{model}"

    async def answer(self, user_text: str, user_id: int, history=None):
        task = classify(user_text)
        pool = [e for e in self.executors if task in e["task_types"]] or self.executors
        messages = [{"role": "system",
                     "content": "Ты полезный ассистент. Отвечай на языке пользователя, по делу."}]
        messages += history or []
        messages.append({"role": "user", "content": user_text})
        errors = []

        agg = self.aggregate
        complex_q = agg.get("enabled") and (
            task in agg.get("tasks", ["analysis"])
            or len(user_text) >= agg.get("min_chars", 160)
        )
        if complex_q:
            workers, seen = [], set()
            for e in pool:                      # берём модели из РАЗНЫХ провайдеров
                if e["provider"].name not in seen:
                    seen.add(e["provider"].name)
                    workers.append(e)
                if len(workers) >= agg.get("workers", 2):
                    break
            if len(workers) >= 2:
                results = await asyncio.gather(
                    *[self._try(e, messages, user_id, task) for e in workers])
                good = [(t, k) for t, k in results if t]
                errors += [k for t, k in results if not t]
                if len(good) >= 2:
                    synth, skey = await self._synthesize(user_text, good, user_id)
                    if synth:
                        names = ", ".join(k for _, k in good)
                        return synth, f"агрегация [{names}] → {skey}"
                if good:
                    return good[0]

        for e in pool:                          # обычная цепочка с fallback
            text, info = await self._try(e, messages, user_id, task)
            if text:
                return text, info
            errors.append(info)
        details = "\n".join(errors[-6:]) or "нет доступных исполнителей"
        raise RuntimeError("Ни одна модель не дала приемлемого ответа "
                           "(лимиты, ошибки или отказ). Попробуй переформулировать или позже.\n\n" + details)