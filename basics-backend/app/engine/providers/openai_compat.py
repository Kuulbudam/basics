"""Any OpenAI-compatible chat endpoint: a local MLX server, Ollama, vLLM,
LM Studio, OpenAI, OpenRouter, Together, Groq ..."""

from app.engine.providers.base import (
    LLMRequest,
    ProviderError,
    default_post,
    is_transient_status,
    retry_after_seconds,
)


class OpenAICompatProvider:
    name = "openai_compat"

    def __init__(
        self,
        base_url: str,
        model: str,
        api_key: str = "",
        timeout: float = 180.0,
        use_json_schema: bool = False,
        send_temperature: bool = True,
        http_post=None,
        reasoning_effort: str = "",
    ):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key
        self.timeout = timeout
        self.use_json_schema = use_json_schema
        self.send_temperature = send_temperature
        self.reasoning_effort = reasoning_effort
        self._post = http_post or default_post

    def _reasoning(self) -> str | None:
        """How hard a reasoning model thinks. Long thinking is slow and eats the
        per-minute token allowance; Basics does not need it."""
        effort = (self.reasoning_effort or "").strip().lower()
        if not effort or effort == "default":
            return None
        model = self.model.lower()
        if "gpt-oss" in model:
            return effort if effort in ("low", "medium", "high") else "low"
        if "qwen3" in model:
            return "none" if effort in ("none", "off", "low") else "default"
        if "gemini" in model:
            return effort if effort in ("low", "medium", "high") else "low"
        return None

    def _endpoint(self) -> str:
        if self.base_url.endswith("/chat/completions"):
            return self.base_url
        if self.base_url.endswith(("/v1", "/openai")):      # .../openai is Google Gemini's address
            return f"{self.base_url}/chat/completions"
        return f"{self.base_url}/v1/chat/completions"

    @staticmethod
    def _messages(request: LLMRequest) -> list[dict]:
        if request.images:
            content = [{"type": "text", "text": request.user}]
            content += [
                {"type": "image_url", "image_url": {"url": url}}
                for url in request.images
            ]
        else:
            content = request.user

        return [
            {"role": "system", "content": request.system},
            {"role": "user", "content": content},
        ]

    def complete(self, request: LLMRequest) -> str:
        body = {
            "model": self.model,
            "messages": self._messages(request),
            "max_tokens": request.max_tokens,
            "stream": False,
        }

        if self.send_temperature:
            body["temperature"] = request.temperature

        effort = self._reasoning()
        if effort:
            body["reasoning_effort"] = effort

        if self.use_json_schema and request.schema:
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {
                    "name": request.task,
                    "strict": False,
                    "schema": request.schema,
                },
            }

        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        try:
            response = self._post(
                self._endpoint(),
                json=body,
                headers=headers,
                timeout=self.timeout,
            )
        except Exception as exc:  # network errors, timeouts
            raise ProviderError(
                f"Could not reach the AI server: {type(exc).__name__}", transient=True
            ) from exc

        if response.status_code >= 400:
            raise ProviderError(
                f"AI server returned HTTP {response.status_code}: "
                f"{response.text[:300]}",
                transient=is_transient_status(response.status_code),
                retry_after=retry_after_seconds(response),
            )

        try:
            data = response.json()
            choice = data["choices"][0]
            content = choice["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise ProviderError("AI server returned an unexpected response.") from exc

        if choice.get("finish_reason") == "length":
            raise ProviderError(
                "The answer was cut off at the token limit. "
                "Increase BASICS_AI_MAX_TOKENS."
            )

        if isinstance(content, list):  # content parts
            content = "".join(
                part.get("text", "") for part in content if isinstance(part, dict)
            )

        if not isinstance(content, str):
            raise ProviderError("AI server returned no text content.")

        return content
