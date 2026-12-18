"""Checagem determinística de escopo (domínio exato e wildcard).

Regras:
- ``example.com`` casa só com ``example.com`` (não com subdomínios).
- ``*.example.com`` casa com qualquer subdomínio (``a.example.com``,
  ``a.b.example.com``), mas NÃO com o domínio raiz ``example.com``.
- Fora de escopo tem precedência sobre dentro de escopo.
- Aceita URL completa, host:porta ou domínio puro.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urlparse

_HOST_RE = re.compile(r"^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+$")


def normalize_host(value: str) -> str:
    """Extrai o hostname limpo de uma URL, host:porta ou domínio."""
    text = (value or "").strip().lower()
    if not text:
        return ""
    if "://" in text:
        text = urlparse(text).hostname or ""
    else:
        text = text.split("/")[0].split("?")[0].split("#")[0]
        text = text.split("@")[-1]
        if ":" in text:  # host:porta
            text = text.rsplit(":", 1)[0]
    text = text.strip().strip(".")
    try:
        text = text.encode("idna").decode("ascii")
    except (UnicodeError, ValueError):
        pass
    return text


def normalize_pattern(value: str) -> str:
    """Normaliza um item de escopo preservando o curinga ``*.`` inicial."""
    text = (value or "").strip().lower()
    if text.startswith("*."):
        return "*." + normalize_host(text[2:])
    return normalize_host(text)


def is_valid_host(host: str) -> bool:
    return bool(_HOST_RE.match(host or ""))


def matches(host: str, pattern: str) -> bool:
    host = normalize_host(host)
    pattern = normalize_pattern(pattern)
    if not host or not pattern:
        return False
    if pattern.startswith("*."):
        base = pattern[2:]
        return host != base and host.endswith("." + base)
    return host == pattern


@dataclass
class ScopeVerdict:
    host: str
    status: str  # "dentro" | "fora" | "indefinido" | "invalido"
    matched: str | None
    reason: str

    @property
    def allowed(self) -> bool:
        return self.status == "dentro"

    def __str__(self) -> str:
        icon = {"dentro": "✅", "fora": "⛔", "indefinido": "❓", "invalido": "⚠️"}[self.status]
        return f"{icon} {self.host or '(vazio)'} — {self.reason}"


def check_scope(target: str, scope_in: list[str], scope_out: list[str]) -> ScopeVerdict:
    host = normalize_host(target)
    if not is_valid_host(host):
        return ScopeVerdict(host, "invalido", None,
                            "não parece um domínio válido; confira o que foi colado")
    for pattern in scope_out or []:
        if matches(host, pattern):
            return ScopeVerdict(host, "fora", normalize_pattern(pattern),
                                f"fora de escopo (casou com '{normalize_pattern(pattern)}'). Não testar.")
    for pattern in scope_in or []:
        if matches(host, pattern):
            return ScopeVerdict(host, "dentro", normalize_pattern(pattern),
                                f"dentro do escopo (casou com '{normalize_pattern(pattern)}')")
    if not scope_in:
        return ScopeVerdict(host, "indefinido", None,
                            "nenhum escopo 'dentro' cadastrado na sessão; cadastre com /escopo dentro <domínio>")
    return ScopeVerdict(host, "indefinido", None,
                        "não casou com nenhum item do escopo; trate como fora até confirmar na página do programa")
