"""One chat completion from any OpenAI-compatible server (LM Studio, Ollama, a cloud API)."""
import json
import urllib.error
import urllib.request

MAX_ANSWER_BYTES = 8 * 1024 * 1024


class LLMError(RuntimeError):
    """The model could not be reached or did not answer."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect would carry the API key to wherever it points."""

    def redirect_request(self, *args, **kwargs):
        return None


class LLM:
    def __init__(self, base_url: str, model: str = "", api_key: str = "", timeout: int = 600):
        self.base_url = base_url.strip().rstrip("/")
        self.model = model.strip()
        self.api_key = api_key.strip()
        self.timeout = timeout

    @property
    def configured(self) -> bool:
        return self.base_url.startswith(("http://", "https://"))

    def complete(self, system: str, user: str) -> str:
        body = {
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "response_format": {"type": "json_object"},
        }
        if self.model:
            body["model"] = self.model
        try:
            return self._post(body)
        except urllib.error.HTTPError as error:
            if error.code != 400:
                raise self._refusal(error) from error
        # Some servers (LM Studio) refuse response_format; the prompt asks for JSON anyway.
        del body["response_format"]
        try:
            return self._post(body)
        except urllib.error.HTTPError as error:
            raise self._refusal(error) from error

    def _refusal(self, error: urllib.error.HTTPError) -> LLMError:
        detail = error.read(500).decode("utf-8", "replace")
        return LLMError(f"The model server answered {error.code}. {detail}".strip())

    def _post(self, body: dict) -> str:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        request = urllib.request.Request(
            f"{self.base_url}/chat/completions", json.dumps(body).encode(), headers, method="POST")
        try:
            with urllib.request.build_opener(_NoRedirect).open(request, timeout=self.timeout) as response:
                data = json.loads(response.read(MAX_ANSWER_BYTES))
            answer = data["choices"][0]["message"]["content"]
        except urllib.error.HTTPError:
            raise
        except (OSError, ValueError, LookupError, TypeError) as error:
            raise LLMError(f"No usable answer from the model server: {error}") from error
        if not isinstance(answer, str) or not answer.strip():
            raise LLMError("The model returned an empty answer.")
        return answer
