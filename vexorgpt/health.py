"""Healthcheck/setup de um comando: verifica e explica, sem travar.

    python -m vexorgpt saude

Timeouts curtos em tudo; nenhum passo espera indefinidamente.
"""
from __future__ import annotations

import json
import os
import sys
import urllib.request
from dataclasses import dataclass

from .config import EXTERNAL_PROVIDERS, Config, is_external, split_provider


@dataclass
class Check:
    name: str
    ok: bool
    detail: str
    fix: str = ""


def _ollama_models(host: str, timeout: float = 2.0) -> list[str] | None:
    try:
        with urllib.request.urlopen(f"{host}/api/tags", timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return [m.get("name", "") for m in data.get("models", [])]
    except Exception:
        return None


def run_health(config: Config, env: dict | None = None,
               ollama_models=None) -> list[Check]:
    env = os.environ if env is None else env
    checks: list[Check] = []

    version = sys.version_info
    checks.append(Check(
        "Python", version >= (3, 10),
        f"{version.major}.{version.minor}.{version.micro}",
        "instale Python 3.10+ em python.org" if version < (3, 10) else ""))

    models = ollama_models(config.ollama_host) if ollama_models else _ollama_models(config.ollama_host)
    if models is None:
        checks.append(Check(
            "Ollama", False, f"não respondeu em {config.ollama_host}",
            "instale em ollama.com e abra o app (ou rode `ollama serve`)"))
        models = []
    else:
        checks.append(Check("Ollama", True,
                            f"respondendo em {config.ollama_host} ({len(models)} modelo(s))"))

    def model_present(name: str) -> bool:
        return any(m == name or m.split(":")[0] == name.split(":")[0] for m in models)

    fast = config.fast_model
    if model_present(fast):
        checks.append(Check("Modelo rápido", True, fast))
    else:
        fix = ("ollama pull qwen3:4b && ollama create vexor -f Modelfile"
               if fast == "vexor" else f"ollama pull {fast}")
        checks.append(Check("Modelo rápido", False,
                            f"'{fast}' não está no Ollama", fix))

    deep = config.deep_model
    if not deep:
        checks.append(Check(
            "Cérebro profundo", False, "não configurado (opcional)",
            "defina VEXOR_DEEP_MODEL, ex.: groq:<modelo> (API) ou qwen3:8b (local maior)"))
    elif is_external(deep):
        provider, bare = split_provider(deep)
        env_name = EXTERNAL_PROVIDERS[provider]["env"]
        has_key = bool(env.get(env_name, "").strip())
        checks.append(Check(
            "Cérebro profundo", has_key,
            f"{provider}:{bare} via API — texto sai da máquina",
            "" if has_key else f"defina a variável {env_name} com sua chave"))
    else:
        present = model_present(deep)
        checks.append(Check(
            "Cérebro profundo", present, f"{deep} (local, Ollama)",
            "" if present else f"ollama pull {deep}"))

    try:
        config.sessions_dir.mkdir(parents=True, exist_ok=True)
        probe = config.sessions_dir / ".write-test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        checks.append(Check("Pasta de sessões", True, str(config.sessions_dir)))
    except OSError as e:
        checks.append(Check("Pasta de sessões", False, str(e),
                            "confira permissão de escrita na pasta do projeto"))
    return checks


def format_health(checks: list[Check]) -> str:
    lines = ["🩺 VexorGPT — checagem rápida", ""]
    for c in checks:
        lines.append(f"{'✅' if c.ok else '❌'} {c.name}: {c.detail}")
        if not c.ok and c.fix:
            lines.append(f"   → {c.fix}")
    lines.append("")
    lines.append("Uso só em programa/lab autorizado, dentro do escopo. "
                 "O VexorGPT não roda scan por você.")
    return "\n".join(lines)
