import ast
import re

MIN_LENGTH = 20  # минимальная длина осмысленного ответа, символов
REFUSAL_MARKERS = [
    "i cannot", "i can't", "i can't help", "i cannot help",
    "as an ai", "i'm unable", "i'm sorry, but",
    "я не могу", "не могу помочь", "как ии",
    "как искусственный интеллект", "к сожалению, я не могу",
    "извините, но я не могу",
]


def _norm(s: str) -> str:
    """Приводим типографские кавычки к прямым, чтобы маркеры совпадали."""
    return (s.replace("\u2019", "'").replace("\u2018", "'")
             .replace("\u00b4", "'").replace("`", "'").lower())


def evaluate(text: str, task: str):
    """Эвристики качества из п. 2.3 ТЗ. Возвращает (годен?, причина)."""
    if not text or not text.strip():
        return False, "пустой ответ"
    t = text.strip()
    if len(t) < MIN_LENGTH:
        return False, f"слишком короткий ответ ({len(t)} симв.)"
    head = _norm(t[:200])
    for m in REFUSAL_MARKERS:
        if m in head:
            return False, f"маркер отказа: {m}"
    if task == "code":
        for block in re.findall(r"```(?:python)?\s*\n(.*?)```", t, re.S):
            try:
                ast.parse(block)
            except SyntaxError as e:
                return False, f"синтаксис кода: {e}"
    return True, "ok"