from __future__ import annotations

import json


def to_json(data) -> str:
    return json.dumps(data, indent=2)


def json_only_rules() -> list[str]:
    return [
        "Output must be valid JSON.",
        "Do not output prose before or after the JSON.",
        "Do not use markdown.",
        "Do not use code fences.",
        "Return exactly one JSON object.",
    ]


def join_rules(*sections: list[str]) -> str:
    lines: list[str] = []
    for section in sections:
        lines.extend(section)
    return "\n".join(f"- {line}" for line in lines)
