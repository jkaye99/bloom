from __future__ import annotations

import json
import re
from typing import Any


def try_parse_json(text: str) -> dict[str, Any] | None:
    try:
        value = json.loads(text)
        if isinstance(value, dict):
            return value
    except Exception:
        pass

    fenced = extract_fenced_json(text)
    if fenced is not None:
        try:
            value = json.loads(fenced)
            if isinstance(value, dict):
                return value
        except Exception:
            pass

    balanced = extract_balanced_json_object(text)
    if balanced is not None:
        try:
            value = json.loads(balanced)
            if isinstance(value, dict):
                return value
        except Exception:
            pass

    return None


def extract_fenced_json(text: str) -> str | None:
    match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.DOTALL)
    if match:
        return match.group(1)
    return None


def extract_balanced_json_object(text: str) -> str | None:
    start = text.find("{")
    if start == -1:
        return None

    depth = 0
    in_string = False
    escape = False

    for i in range(start, len(text)):
        ch = text[i]

        if in_string:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_string = False
            continue

        if ch == '"':
            in_string = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[start : i + 1]

    return None
