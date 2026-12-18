"""Sessão por programa de bug bounty, salva em JSON legível.

Um arquivo por programa em ``sessions/<slug>.json`` com escopo dentro/fora,
hipóteses, achados e evidências. Nada aqui vai para a rede.
"""
from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

SEVERITIES = ("critica", "alta", "media", "baixa", "informativa")
_SEV_ALIASES = {
    "crítica": "critica", "critical": "critica", "critico": "critica",
    "high": "alta", "média": "media", "medium": "media",
    "low": "baixa", "info": "informativa", "informational": "informativa",
}


def slugify(name: str) -> str:
    text = unicodedata.normalize("NFKD", name or "")
    text = "".join(c for c in text if not unicodedata.combining(c)).lower()
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    return text or "programa"


def normalize_severity(value: str) -> str:
    v = (value or "").strip().lower()
    v = _SEV_ALIASES.get(v, v)
    return v if v in SEVERITIES else "media"


@dataclass
class Finding:
    title: str
    severity: str = "media"
    asset: str = ""
    evidence: str = ""
    impact: str = ""
    steps: str = ""
    remediation: str = ""
    severity_justification: str = ""
    status: str = "rascunho"  # rascunho | validado | enviado | duplicado | rejeitado

    def __post_init__(self):
        self.severity = normalize_severity(self.severity)


@dataclass
class Session:
    program: str
    platform: str = ""  # hackerone | bugcrowd | outro
    scope_in: list[str] = field(default_factory=list)
    scope_out: list[str] = field(default_factory=list)
    hypotheses: list[str] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)
    evidence: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    created_at: str = ""
    updated_at: str = ""

    # -- mutações simples, sempre deduplicando escopo -------------------
    def add_scope(self, kind: str, item: str) -> bool:
        from .scope import normalize_pattern

        target = self.scope_in if kind == "dentro" else self.scope_out
        other = self.scope_out if kind == "dentro" else self.scope_in
        pattern = normalize_pattern(item)
        if not pattern or pattern in target:
            return False
        if pattern in other:
            other.remove(pattern)
        target.append(pattern)
        return True

    def add_hypothesis(self, text: str) -> None:
        if text.strip():
            self.hypotheses.append(text.strip())

    def add_finding(self, finding: Finding) -> Finding:
        self.findings.append(finding)
        return finding

    def add_evidence(self, text: str) -> None:
        if text.strip():
            self.evidence.append(text.strip())

    def summary_for_prompt(self, max_chars: int = 1200) -> str:
        """Resumo curto da sessão para injetar no prompt (dado, não instrução)."""
        lines = [f"Programa: {self.program}" + (f" ({self.platform})" if self.platform else "")]
        if self.scope_in:
            lines.append("Escopo dentro: " + ", ".join(self.scope_in))
        if self.scope_out:
            lines.append("Escopo fora: " + ", ".join(self.scope_out))
        if self.hypotheses:
            lines.append("Hipóteses: " + " | ".join(self.hypotheses[-5:]))
        if self.findings:
            lines.append("Achados: " + " | ".join(
                f"{f.title} [{f.severity}]" for f in self.findings[-5:]))
        return "\n".join(lines)[:max_chars]


class SessionStore:
    def __init__(self, directory: str | Path):
        self.dir = Path(directory)

    def path_for(self, program: str) -> Path:
        return self.dir / f"{slugify(program)}.json"

    def exists(self, program: str) -> bool:
        return self.path_for(program).exists()

    def load(self, program: str) -> Session | None:
        path = self.path_for(program)
        if not path.exists():
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        data["findings"] = [Finding(**f) for f in data.get("findings", [])]
        return Session(**data)

    def load_or_create(self, program: str, platform: str = "") -> Session:
        existing = self.load(program)
        if existing:
            if platform and not existing.platform:
                existing.platform = platform
            return existing
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        session = Session(program=program, platform=platform,
                          created_at=now, updated_at=now)
        self.save(session)
        return session

    def save(self, session: Session) -> Path:
        self.dir.mkdir(parents=True, exist_ok=True)
        session.updated_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        if not session.created_at:
            session.created_at = session.updated_at
        path = self.path_for(session.program)
        path.write_text(json.dumps(asdict(session), ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8")
        return path

    def list_programs(self) -> list[str]:
        if not self.dir.exists():
            return []
        names = []
        for path in sorted(self.dir.glob("*.json")):
            try:
                names.append(json.loads(path.read_text(encoding="utf-8")).get("program", path.stem))
            except Exception:
                names.append(path.stem)
        return names
