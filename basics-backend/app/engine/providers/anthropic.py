"""Anthropic Messages API.

Structured output is obtained by forcing a tool call whose input schema is the
expected JSON schema. The tool input comes back already as JSON."""

import json

from app.engine.providers.base import (
    LLMRequest,
    ProviderError,
    default_post,
    is_transient_status,
    retry_after_seconds,
)

API_URL = "https://api.anthropic.com/v1/messages"
API_VERSION = "2023-06-01"


def _image_block(url: str) -> dict:
    if url.startswith("data:") and ";base64," in url:
        header, data = url.split(",", 1)
        media_type = header[5:].split(";")[0] or "image/jpeg"
        return {
            "type": "image",
            "source": {"type": "base64", "media_type": media_type, "data": data},
        }

    return {"type": "image", "source": {"type": "url", "url": url}}


class AnthropicProvider:
    name = "anthropic"

    def __init__(
        self,
        model: str,
        api_key: str,
        timeout: float = 120.0,
        send_temperature: bool = True,
        use_tools: bool = True,
        api_url: str = API_URL,
        http_post=None,
    ):
        if not api_key:
            raise ValueError("BASICS_AI_API_KEY is required for the anthropic provider.")

        self.model = model
        self.api_key = api_key
        self.timeout = timeout
        self.send_temperature = send_temperature
        self.use_tools = use_tools
        self.api_url = api_url
        self._post = http_post or default_post

    def complete(self, request: LLMRequest) -> str:
        content = [{"type": "text", "text": request.user}]
        content += [_image_block(url) for url in request.images]

        body = {
            "model": self.model,
            "max_tokens": request.max_tokens,
            "system": request.system,
            "messages": [{"role": "user", "content": content}],
        }

        if self.send_temperature:
            body["temperature"] = request.temperature

        if request.schema and self.use_tools:
            body["tools"] = [
                {
                    "name": "emit_result",
                    "description": "Return the final structured result.",
                    "input_schema": request.schema,
                }
            ]
            body["tool_choice"] = {"type": "tool", "name": "emit_result"}

        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": API_VERSION,
            "content-type": "application/json",
        }

        try:
            response = self._post(
                self.api_url,
                json=body,
                headers=headers,
                timeout=self.timeout,
            )
        except Exception as exc:
            raise ProviderError(f"Could not reach the Anthropic API: {type(exc).__name__}", transient=True) from exc

        if response.status_code >= 400:
            raise ProviderError(
                f"Anthropic API returned HTTP {response.status_code}: "
                f"{response.text[:300]}",
                transient=is_transient_status(response.status_code),
                retry_after=retry_after_seconds(response),
            )

        try:
            data = response.json()
            blocks = data["content"]
        except (ValueError, KeyError, TypeError) as exc:
            raise ProviderError("Anthropic API returned an unexpected response.") from exc

        if data.get("stop_reason") == "max_tokens":
            raise ProviderError(
                "The answer was cut off at the token limit. "
                "Increase BASICS_AI_MAX_TOKENS."
            )

        text_parts = []

        for block in blocks:
            if block.get("type") == "tool_use":
                return json.dumps(block.get("input", {}), ensure_ascii=False)
            if block.get("type") == "text":
                text_parts.append(block.get("text", ""))

        return "".join(text_parts)
