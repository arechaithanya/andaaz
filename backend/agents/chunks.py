"""Bound the actual serialized Ollama payload, including JSON escaping."""
import json

LIMIT = 6000


def size(rows):
    return len(json.dumps(rows, ensure_ascii=False).encode("utf-8"))


def fragments(text):
    """Bound even a single untimed transcript. Keep every character."""
    # 800 characters fit even if each becomes a six-byte JSON escape.
    while len(text) > 800:
        cut = text.rfind(" ", 400, 800) + 1 or 800
        yield text[:cut]
        text = text[cut:]
    yield text


def batches(rows):
    """Keep one prior passage for context. IDs never depend on batch position."""
    group = []
    for row in rows:
        if size([row]) > LIMIT:
            raise ValueError("Oversized passage")
        if group and (len(group) >= 60 or size(group + [row]) > LIMIT):
            yield group
            group = group[-1:] if len(group) > 1 and size(group[-1:] + [row]) <= LIMIT else []
        group.append(row)
    if group:
        yield group
