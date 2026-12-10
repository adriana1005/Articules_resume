"""Cliente LLM com cache em disco, limite de ritmo e retry.

Lê a configuração a partir de variáveis de ambiente / ficheiro .env
(LLM_BASE_URL, LLM_MODEL, LLM_API_KEY).
"""

import hashlib
import json
import os
import time
from collections import deque
from pathlib import Path

from dotenv import load_dotenv
from openai import APIConnectionError, APIStatusError, OpenAI, RateLimitError

load_dotenv()


def estimate_tokens(text: str) -> int:
    """Estimativa grosseira: ~4 caracteres por token."""
    return max(1, len(text) // 4)


class RateLimiter:
    """Janela deslizante de 60 s sobre pedidos e tokens por minuto."""

    def __init__(self, max_rpm: int = 9999, max_tpm: int = 10_000_000):
        self.max_rpm = max_rpm
        self.max_tpm = max_tpm
        self.events = deque()  # (instante, tokens)

    def wait(self, tokens: int) -> None:
        while True:
            now = time.monotonic()
            while self.events and now - self.events[0][0] >= 60:
                self.events.popleft()
            used = sum(t for _, t in self.events)
            fits = used + tokens <= self.max_tpm
            if len(self.events) < self.max_rpm and (fits or not self.events):
                self.events.append((now, tokens))
                return
            pause = 60 - (now - self.events[0][0]) + 0.1
            time.sleep(max(pause, 0.5))


class LLMClient:
    def __init__(
        self,
        model: str | None = None,
        api_key: str | None = None,
        base_url: str | None = None,
        cache_dir: str = ".cache",
        max_rpm: int = 9999,
        max_tpm: int = 10_000_000,
        max_retries: int = 6,
    ):
        resolved_url = base_url or os.getenv("LLM_BASE_URL")
        if not resolved_url:
            raise RuntimeError(
                "Define LLM_BASE_URL no ficheiro .env ou nas variáveis de ambiente."
            )

        self.model = model or os.getenv("LLM_MODEL")
        if not self.model:
            raise RuntimeError(
                "Define LLM_MODEL no ficheiro .env ou nas variáveis de ambiente."
            )

        is_local_ollama = (
            "localhost:11434" in resolved_url
            or "127.0.0.1:11434" in resolved_url
        )
        key = (
            api_key
            or os.getenv("LLM_API_KEY")
            or ("ollama" if is_local_ollama else None)
        )
        if not key:
            raise RuntimeError(
                "Falta a chave da API. Define LLM_API_KEY no ficheiro .env."
            )

        self.client = OpenAI(
            api_key=key,
            base_url=resolved_url,
            max_retries=0,  # o retry é feito aqui, com controlo total
        )
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.limiter = RateLimiter(max_rpm, max_tpm)
        self.max_retries = max_retries
        self.stats = {"calls": 0, "cache_hits": 0, "retries": 0}

    def _cache_path(self, messages, temperature, max_tokens) -> Path:
        payload = json.dumps(
            [self.model, messages, temperature, max_tokens], ensure_ascii=False
        )
        digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
        return self.cache_dir / f"{digest}.json"

    def complete(
        self,
        system: str,
        user: str,
        temperature: float = 0.2,
        max_tokens: int = 1500,
    ) -> str:
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ]
        path = self._cache_path(messages, temperature, max_tokens)
        if path.exists():
            self.stats["cache_hits"] += 1
            return json.loads(path.read_text(encoding="utf-8"))["text"]

        # Em modelos de raciocínio (gpt-oss), os tokens de "pensamento" contam para
        # o limite de saída. Pede-se pouco raciocínio e deixa-se margem extra.
        extra = {}
        effort = os.getenv("LLM_REASONING_EFFORT", "low")
        if effort and "gpt-oss" in self.model:
            extra["reasoning_effort"] = effort
        current_max = max_tokens * 2 if extra else max_tokens

        last_error = None
        for attempt in range(self.max_retries):
            budget = estimate_tokens(system + user) + current_max // 2
            self.limiter.wait(budget)
            try:
                resp = self.client.chat.completions.create(
                    model=self.model,
                    messages=messages,
                    temperature=temperature,
                    max_tokens=current_max,
                    **extra,
                )
                text = (resp.choices[0].message.content or "").strip()
                if not text:
                    # Resposta vazia: o raciocínio comeu o limite. Repete com mais margem.
                    if current_max >= max_tokens * 6:
                        raise RuntimeError(
                            "Resposta vazia mesmo com margem extra de tokens. "
                            "Tenta outro modelo."
                        )
                    current_max *= 2
                    self.stats["retries"] += 1
                    continue
                self.stats["calls"] += 1
                path.write_text(
                    json.dumps({"model": self.model, "text": text}, ensure_ascii=False),
                    encoding="utf-8",
                )
                return text
            except RateLimitError as e:
                last_error = e
                delay = _retry_after(e) or min(2 ** attempt * 2, 60)
            except (APIConnectionError, APIStatusError) as e:
                if isinstance(e, APIStatusError) and e.status_code < 500:
                    raise  # erros 4xx (exceto 429) não se repetem
                last_error = e
                delay = min(2 ** attempt * 2, 60)
            self.stats["retries"] += 1
            time.sleep(delay)
        raise RuntimeError(f"Falhou depois de {self.max_retries} tentativas: {last_error}")


def _retry_after(error) -> float | None:
    try:
        value = error.response.headers.get("retry-after")
        return float(value) + 0.5 if value else None
    except Exception:
        return None