from __future__ import annotations

import json
import re
from typing import Any

from google import genai


class LlmError(RuntimeError):
    pass


class GeminiReviewer:
    def __init__(self, model: str = "gemini-3.1-pro-preview", api_key: str | None = None):
        self.client = genai.Client(api_key=api_key) if api_key else genai.Client()
        self.model = model

    def generate_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        text = self._generate_text(system_prompt, user_prompt)

        parsed = _try_parse_json(text)
        if parsed is not None:
            return parsed

        repair_prompt = (
            "Reformat your previous response into valid JSON only.\n\n"
            "Do not include prose, markdown, headings, or code fences.\n"
            "Return exactly one JSON object.\n\n"
            "Previous response:\n"
            f"{text[:4000]}"
        )

        repaired_text = self._generate_text(system_prompt, repair_prompt)
        repaired = _try_parse_json(repaired_text)
        if repaired is not None:
            return repaired

        raise LlmError(
            "Failed to parse Gemini JSON response after retry.\n\n"
            f"First response:\n{text}\n\n"
            f"Retry response:\n{repaired_text}"
        )

    def _generate_text(self, system_prompt: str, user_prompt: str) -> str:
        response = self.client.models.generate_content(
            model=self.model,
            contents=user_prompt,
            config=genai.types.GenerateContentConfig(
                system_instruction=system_prompt,
            ),
        )

        text = getattr(response, "text", None)
        if not text:
            raise LlmError("Gemini returned an empty response.")

        return text.strip()


def _try_parse_json(text: str) -> dict[str, Any] | None:
    try:
        value = json.loads(text)
        if isinstance(value, dict):
            return value
    except Exception:
        pass

    fenced = _extract_fenced_json(text)
    if fenced is not None:
        try:
            value = json.loads(fenced)
            if isinstance(value, dict):
                return value
        except Exception:
            pass

    balanced = _extract_balanced_json_object(text)
    if balanced is not None:
        try:
            value = json.loads(balanced)
            if isinstance(value, dict):
                return value
        except Exception:
            pass

    return None


def _extract_fenced_json(text: str) -> str | None:
    match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.DOTALL)
    if match:
        return match.group(1)
    return None


def _extract_balanced_json_object(text: str) -> str | None:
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
