from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Protocol, TypeVar

import httpx
from dotenv import load_dotenv
from pydantic import BaseModel, ValidationError

ROOT_ENV = Path(__file__).resolve().parents[2] / ".env"
load_dotenv(ROOT_ENV)

T = TypeVar("T", bound=BaseModel)


class LLMError(RuntimeError):
    """Raised when the LLM provider fails or returns invalid structured output."""


class LLMClient(Protocol):
    def generate_structured(
        self, prompt: str, schema_model: type[T], system_prompt: str = ""
    ) -> T: ...

    def generate_text(self, prompt: str, system_prompt: str = "") -> str: ...


class GeminiClient:
    """Provider-agnostic wrapper implementation for Google Gemini REST API."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        timeout: float = 45.0,
    ) -> None:
        self.api_key = api_key or os.getenv("GEMINI_API_KEY", "")
        self.model = model or os.getenv("GEMINI_MODEL", "gemini-3.5-flash")
        self.timeout = timeout

    def _call_api(
        self,
        prompt: str,
        system_prompt: str = "",
        json_mode: bool = False,
    ) -> str:
        if not self.api_key:
            raise LLMError(
                "GEMINI_API_KEY is missing. Set it in .env or switch to Cached mode."
            )

        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model}:generateContent?key={self.api_key}"
        )
        payload: dict = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.1},
        }
        if system_prompt:
            payload["systemInstruction"] = {"parts": [{"text": system_prompt}]}
        if json_mode:
            payload["generationConfig"]["responseMimeType"] = "application/json"

        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.post(url, json=payload)
        except httpx.HTTPError as exc:
            raise LLMError(f"Network error calling Gemini API: {exc}") from exc

        if resp.status_code >= 400:
            raise LLMError(
                f"Gemini API returned HTTP {resp.status_code}: {resp.text[:300]}"
            )

        data = resp.json()
        try:
            return data["candidates"][0]["content"]["parts"][0]["text"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError(f"Unexpected Gemini response format: {data}") from exc

    def generate_structured(
        self, prompt: str, schema_model: type[T], system_prompt: str = ""
    ) -> T:
        schema_json = json.dumps(schema_model.model_json_schema(), indent=2)
        full_system = (
            f"{system_prompt}\n\n"
            f"Return ONLY valid JSON matching this exact JSON Schema:\n{schema_json}"
        ).strip()

        raw = self._call_api(prompt, system_prompt=full_system, json_mode=True)
        try:
            return schema_model.model_validate_json(raw)
        except ValidationError as first_err:
            # Retry once with the validation error feedback
            retry_prompt = (
                f"{prompt}\n\n"
                f"Your previous JSON output failed Pydantic validation with:\n{first_err}\n"
                f"Fix the JSON and return ONLY valid JSON matching the schema."
            )
            raw_retry = self._call_api(
                retry_prompt, system_prompt=full_system, json_mode=True
            )
            try:
                return schema_model.model_validate_json(raw_retry)
            except ValidationError as second_err:
                raise LLMError(
                    f"Structured output failed schema validation after retry: {second_err}"
                ) from second_err

    def generate_text(self, prompt: str, system_prompt: str = "") -> str:
        return self._call_api(prompt, system_prompt=system_prompt, json_mode=False)
