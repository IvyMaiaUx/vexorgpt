"""Configuração por variáveis de ambiente (nenhuma chave no código).

Cérebro rápido (local):  VEXOR_FAST_MODEL   (padrão: vexor, via Ollama)
                         OLLAMA_HOST        (padrão: http://localhost:11434)
Cérebro profundo:        VEXOR_DEEP_MODEL   ex.: groq:<modelo>, mistral:<modelo>,
                                            openrouter:<modelo> ou modelo local maior
                                            (sem prefixo = Ollama local)
Chaves de API:           GROQ_API_KEY / MISTRAL_API_KEY / OPENROUTER_API_KEY
Autorizar API sem perguntar toda vez: VEXOR_ALLOW_EXTERNAL=1
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

EXTERNAL_PROVIDERS = {
    "mistral": {"env": "MISTRAL_API_KEY",
                "url": "https://api.mistral.ai/v1/chat/completions"},
    "groq": {"env": "GROQ_API_KEY",
             "url": "https://api.groq.com/openai/v1/chat/completions"},
    "openrouter": {"env": "OPENROUTER_API_KEY",
                   "url": "https://openrouter.ai/api/v1/chat/completions"},
}

ROOT = Path(__file__).resolve().parent.parent


@dataclass
class Config:
    fast_model: str = "vexor"
    deep_model: str = ""  # vazio = sem cérebro profundo configurado
    ollama_host: str = "http://localhost:11434"
    allow_external: bool = False
    sessions_dir: Path = ROOT / "sessions"
    timeout: int = 120

    @classmethod
    def from_env(cls, env: dict | None = None) -> "Config":
        env = os.environ if env is None else env
        return cls(
            fast_model=env.get("VEXOR_FAST_MODEL", "vexor").strip() or "vexor",
            deep_model=env.get("VEXOR_DEEP_MODEL", "").strip(),
            ollama_host=env.get("OLLAMA_HOST", "http://localhost:11434").rstrip("/"),
            allow_external=env.get("VEXOR_ALLOW_EXTERNAL", "").strip() in ("1", "true", "sim"),
            sessions_dir=Path(env.get("VEXOR_SESSIONS_DIR", str(ROOT / "sessions"))),
        )


def split_provider(model: str) -> tuple[str | None, str]:
    """'groq:llama-x' -> ('groq', 'llama-x'); 'qwen3:8b' -> (None, 'qwen3:8b')."""
    if ":" in model:
        prefix, rest = model.split(":", 1)
        if prefix.lower() in EXTERNAL_PROVIDERS and rest.strip():
            return prefix.lower(), rest.strip()
    return None, model


def is_external(model: str) -> bool:
    return split_provider(model)[0] is not None
