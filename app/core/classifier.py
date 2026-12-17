KEYWORDS = {
    "code": ["код", "code", "python", "скрипт", "функци", "баг", "ошибк",
             "программ", "sql", "html", "javascript", "исправь"],
    "search": ["найди", "поищи", "новости", "кто такой", "что такое",
               "сколько стоит", "когда вышел"],
    "analysis": ["проанализируй", "сравни", "плюсы и минусы", "почему",
                 "разбери", "оцени"],
}


def classify(text: str) -> str:
    t = text.lower()
    for task, words in KEYWORDS.items():
        if any(w in t for w in words):
            return task
    return "text"