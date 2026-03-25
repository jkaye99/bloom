from __future__ import annotations

import json
import re
from collections.abc import Callable
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from .config import JsonMode
from .errors import ProviderResponseError


ModelT = TypeVar("ModelT", bound=BaseModel)
MAX_VALIDATION_PAYLOAD_CHARS = 4000
MAX_REPAIR_RESPONSE_CHARS = 4000


JsonTextGenerator = Callable[[str, str, bool], str]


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


def build_repair_prompt(
    previous_response: str,
    *,
    max_repair_response_chars: int = MAX_REPAIR_RESPONSE_CHARS,
) -> str:
    return (
        "Reformat your previous response into valid JSON only.\n\n"
        "Do not include prose, markdown, headings, or code fences.\n"
        "Return exactly one JSON object.\n\n"
        "Previous response:\n"
        f"{previous_response[:max_repair_response_chars]}"
    )


def generate_json_with_repair(
    *,
    system_prompt: str,
    user_prompt: str,
    json_mode: JsonMode,
    generate_text: JsonTextGenerator,
    retry_failure_message: str,
    max_repair_response_chars: int = MAX_REPAIR_RESPONSE_CHARS,
) -> dict[str, Any]:
    first_response = generate_text(
        system_prompt,
        user_prompt,
        json_mode.supports_native_json_mode,
    )

    parsed = try_parse_json(first_response)
    if parsed is not None:
        return parsed

    if not json_mode.uses_repair_prompt:
        raise ProviderResponseError(
            f"{retry_failure_message}\n\n"
            f"First response:\n{first_response}"
        )

    repair_prompt = build_repair_prompt(
        first_response,
        max_repair_response_chars=max_repair_response_chars,
    )
    repaired_response = generate_text(system_prompt, repair_prompt, False)
    repaired = try_parse_json(repaired_response)
    if repaired is not None:
        return repaired

    raise ProviderResponseError(
        f"{retry_failure_message}\n\n"
        f"First response:\n{first_response}\n\n"
        f"Retry response:\n{repaired_response}"
    )


def format_validation_error(exc: ValidationError) -> str:
    lines: list[str] = []

    for error in exc.errors(include_url=False):
        loc = error.get("loc", ())
        path = ".".join(str(part) for part in loc) if loc else "<root>"
        msg = error.get("msg", "Validation error")
        lines.append(f"- {path}: {msg}")

    return "\n".join(lines) if lines else "- <root>: Validation error"


def validate_model_payload(
    model_type: type[ModelT],
    payload: Any,
    *,
    stage_name: str,
) -> ModelT:
    try:
        return model_type.model_validate(payload, strict=True)
    except ValidationError as exc:
        payload_text = json.dumps(payload, indent=2, default=str)
        if len(payload_text) > MAX_VALIDATION_PAYLOAD_CHARS:
            payload_text = payload_text[:MAX_VALIDATION_PAYLOAD_CHARS] + "..."

        raise ProviderResponseError(
            f"{stage_name.capitalize()} response did not match expected schema.\n\n"
            f"Validation errors:\n{format_validation_error(exc)}\n\n"
            f"Payload:\n{payload_text}"
        ) from exc
