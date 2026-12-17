import os
import httpx


class ProviderError(Exception):
    def __init__(self, status: int, message: str):
        self.status = status
        super().__init__(f"HTTP {status}: {message}")


class OpenAICompatibleProvider:
    """Универсальный адаптер для OpenAI-совместимых API."""

    def __init__(self, name: str, cfg: dict):
        self.name = name
        self.base_url = cfg["base_url"].rstrip("/")
        self.chat_path = cfg.get("chat_path", "/chat/completions")
        self.api_key_env = cfg.get("api_key_env")
        self.api_key = os.getenv(self.api_key_env, "").strip() if self.api_key_env else ""
        self.timeout = float(cfg.get("timeout", 90))
        self.extra_body = cfg.get("extra_body", {})

    async def chat(self, model: str, messages: list) -> str:
        if self.api_key_env and not self.api_key:
            raise ProviderError(0, f"не задан ключ для {self.name}")
        payload = {"model": model, "messages": messages, **self.extra_body}
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                r = await client.post(self.base_url + self.chat_path,
                                      json=payload, headers=headers)
        except httpx.TimeoutException:
            raise ProviderError(408, "таймаут ответа")
        except httpx.HTTPError as e:
            raise ProviderError(0, f"сетевая ошибка: {e}")
        if r.status_code != 200:
            raise ProviderError(r.status_code, r.text[:300])
        try:
            text = r.json()["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, TypeError, ValueError):
            raise ProviderError(0, "непонятный формат ответа")
        return text.strip()