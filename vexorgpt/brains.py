"""Dois cérebros: rápido local (Ollama) e profundo (API ou modelo maior).

- Rápido: sempre local via Ollama, para conversa/triagem.
- Profundo: VEXOR_DEEP_MODEL — ``groq:|mistral:|openrouter:<modelo>`` (API,
  o texto SAI da máquina) ou um modelo local maior no Ollama.
- Roteamento 'auto': chat/triagem -> rápido; hipóteses/validação/relatório
  -> profundo se configurado, senão rápido com aviso.
- Fallback claro: se o profundo falhar, tenta o rápido e avisa. Se o
  rápido falhar, erro honesto com dica do healthcheck — nunca resposta fingida.

O transporte HTTP é injetável (``transport=``) para testes com mock.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass, field

from .config import EXTERNAL_PROVIDERS, Config, is_external, split_provider
from .prompts import max_tokens_for, preferred_brain


class BrainError(Exception):
    pass


@dataclass
class Reply:
    text: str
    brain: str            # "rapido" | "profundo"
    model: str
    external: bool        # True se o texto saiu da máquina (API)
    notices: list[str] = field(default_factory=list)


def _http_post_json(url: str, payload: dict, headers: dict, timeout: int) -> dict:
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode("utf-8"), method="POST",
        headers={"Content-Type": "application/json", **headers})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "ignore")[:300]
        raise BrainError(f"HTTP {e.code} de {url}: {body}") from e
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise BrainError(f"sem conexão com {url}: {e}") from e


class Brains:
    def __init__(self, config: Config, transport=None, env: dict | None = None):
        self.config = config
        self.transport = transport or _http_post_json
        self.env = os.environ if env is None else env

    # -- escolha do cérebro ---------------------------------------------
    def choose(self, task: str, preference: str = "auto") -> tuple[str, str, list[str]]:
        """Retorna (cérebro, modelo, avisos) sem chamar rede."""
        notices: list[str] = []
        want = preference if preference in ("rapido", "profundo") else preferred_brain(task)
        if want == "profundo":
            if self.config.deep_model:
                if is_external(self.config.deep_model):
                    provider, _ = split_provider(self.config.deep_model)
                    notices.append(
                        f"⚠️ Cérebro profundo via API ({provider}): o texto desta conversa "
                        "sai da sua máquina. Não cole segredo nem dado de alvo sensível.")
                return "profundo", self.config.deep_model, notices
            notices.append("Cérebro profundo não configurado (VEXOR_DEEP_MODEL); "
                           "usando o rápido local. A resposta pode ficar mais rasa.")
            return "rapido", self.config.fast_model, notices
        return "rapido", self.config.fast_model, notices

    # -- chamadas ---------------------------------------------------------
    def _call_ollama(self, model: str, messages: list[dict], max_tokens: int) -> str:
        data = self.transport(
            f"{self.config.ollama_host}/api/chat",
            {"model": model, "messages": messages, "stream": False,
             "options": {"num_predict": max_tokens, "temperature": 0.3}},
            {}, self.config.timeout)
        text = (data.get("message") or {}).get("content", "").strip()
        if not text:
            raise BrainError(f"Ollama respondeu vazio (modelo '{model}'). "
                             "Confira com: python -m vexorgpt saude")
        return text

    def _call_external(self, provider: str, model: str,
                       messages: list[dict], max_tokens: int) -> str:
        info = EXTERNAL_PROVIDERS[provider]
        key = self.env.get(info["env"], "").strip()
        if not key:
            raise BrainError(f"chave {info['env']} não definida no ambiente; "
                             "o cérebro profundo via API não pode ser usado")
        data = self.transport(
            info["url"],
            {"model": model, "messages": messages,
             "max_tokens": max_tokens, "temperature": 0.3},
            {"Authorization": f"Bearer {key}"}, self.config.timeout)
        try:
            text = data["choices"][0]["message"]["content"].strip()
        except (KeyError, IndexError, TypeError, AttributeError) as e:
            raise BrainError(f"resposta inesperada da API {provider}") from e
        if not text:
            raise BrainError(f"API {provider} respondeu vazio")
        return text

    def _call(self, model: str, messages: list[dict], max_tokens: int) -> str:
        provider, bare = split_provider(model)
        if provider:
            return self._call_external(provider, bare, messages, max_tokens)
        return self._call_ollama(model, messages, max_tokens)

    def ask(self, messages: list[dict], task: str = "chat",
            preference: str = "auto") -> Reply:
        brain, model, notices = self.choose(task, preference)
        max_tokens = max_tokens_for(task)
        try:
            text = self._call(model, messages, max_tokens)
            return Reply(text, brain, model, is_external(model), notices)
        except BrainError as deep_error:
            if brain != "profundo":
                raise BrainError(
                    f"{deep_error}\nDica: rode `python -m vexorgpt saude` para ver o que falta."
                ) from deep_error
            notices.append(f"Cérebro profundo falhou ({deep_error}); "
                           "tentando o rápido local.")
            text = self._call(self.config.fast_model, messages, max_tokens)
            return Reply(text, "rapido", self.config.fast_model, False, notices)
