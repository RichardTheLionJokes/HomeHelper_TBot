"""Vision-модель по OpenAI-совместимому API.

Один провайдер покрывает OpenRouter, Groq, Mistral, Together, Ollama, LM Studio
и любой другой сервис с эндпоинтом /chat/completions.
"""

from __future__ import annotations

import base64
import logging

import httpx

from ..images import PreparedImage
from ..models import ReceiptDraft
from .base import ExtractError, NotConfigured
from .parsing import draft_from_llm, extract_json_object
from .prompts import SYSTEM_PROMPT, USER_PROMPT

log = logging.getLogger(__name__)


class OpenAiCompatibleVlm:
    name = "vlm"

    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        *,
        json_mode: bool = True,
        timeout: float = 120.0,
        proxy: str = "",
    ) -> None:
        self._base_url = (base_url or "").strip().rstrip("/")
        self._api_key = (api_key or "").strip()
        self._model = (model or "").strip()
        self._json_mode = json_mode
        self._timeout = timeout
        self._proxy = (proxy or "").strip()

    @property
    def enabled(self) -> bool:
        return bool(self._base_url and self._model)

    @property
    def target(self) -> str:
        return f"{self._base_url} · {self._model}" if self.enabled else "не настроено"

    async def extract(self, image: PreparedImage) -> ReceiptDraft:
        if not self.enabled:
            raise NotConfigured("VLM_BASE_URL и VLM_MODEL не заданы")

        payload: dict = {
            "model": self._model,
            "temperature": 0,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": USER_PROMPT},
                        {
                            "type": "image_url",
                            "image_url": {"url": self._data_url(image.jpeg)},
                        },
                    ],
                },
            ],
        }
        if self._json_mode:
            payload["response_format"] = {"type": "json_object"}

        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"

        url = f"{self._base_url}/chat/completions"
        client_kwargs: dict = {"timeout": self._timeout}
        if self._proxy:
            client_kwargs["proxy"] = self._proxy

        try:
            async with httpx.AsyncClient(**client_kwargs) as client:
                response = await client.post(url, json=payload, headers=headers)
        except httpx.HTTPError as exc:
            raise ExtractError(f"нет связи с моделью: {exc}") from exc

        if response.status_code != 200:
            snippet = response.text[:300].replace("\n", " ")
            raise ExtractError(f"модель ответила HTTP {response.status_code}: {snippet}")

        try:
            body = response.json()
            content = body["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise ExtractError("неожиданный формат ответа модели") from exc
        if isinstance(content, list):  # некоторые провайдеры отдают список блоков
            content = "".join(
                part.get("text", "") for part in content if isinstance(part, dict)
            )

        log.debug("vlm raw: %s", str(content)[:1000])
        try:
            data = extract_json_object(str(content))
        except ValueError as exc:
            raise ExtractError(str(exc)) from exc

        try:
            return draft_from_llm(data, provider=f"vlm:{self._model}")
        except ValueError as exc:
            raise ExtractError(str(exc)) from exc

    @staticmethod
    def _data_url(jpeg: bytes) -> str:
        encoded = base64.b64encode(jpeg).decode("ascii")
        return f"data:image/jpeg;base64,{encoded}"
