"""Gerador determinístico de relatório (HackerOne/Bugcrowd) + checklist.

O relatório sai só dos dados da sessão: o que falta vira [PREENCHER],
nunca é inventado pelo modelo.
"""
from __future__ import annotations

from .session import Finding, Session

_SEV_LABEL = {
    "critica": "Crítica", "alta": "Alta", "media": "Média",
    "baixa": "Baixa", "informativa": "Informativa",
}
_SEV_EN = {
    "critica": "Critical", "alta": "High", "media": "Medium",
    "baixa": "Low", "informativa": "Informational",
}


def evidence_checklist(finding: Finding) -> list[str]:
    """Retorna o que falta para o achado estar pronto para enviar."""
    missing = []
    if not finding.title.strip():
        missing.append("título claro (o quê + onde)")
    if not finding.asset.strip():
        missing.append("ativo afetado (URL/host dentro do escopo)")
    if not finding.evidence.strip():
        missing.append("evidência concreta (request/response, print, ID de objeto)")
    if not finding.steps.strip():
        missing.append("passos de reprodução numerados, do zero")
    if not finding.impact.strip():
        missing.append("impacto demonstrado (o que um atacante ganha de verdade)")
    if not finding.severity_justification.strip():
        missing.append("justificativa da severidade (quem explora, pré-requisitos, alcance)")
    if not finding.remediation.strip():
        missing.append("remediação sugerida e verificável")
    return missing


def _field(value: str) -> str:
    return value.strip() if value and value.strip() else "[PREENCHER]"


def finding_report(session: Session, finding: Finding, platform: str = "hackerone") -> str:
    platform = (platform or session.platform or "hackerone").lower()
    missing = evidence_checklist(finding)
    lines: list[str] = []

    if platform == "bugcrowd":
        lines += [
            f"# {finding.title or '[PREENCHER: título]'}",
            "",
            f"**Target:** {_field(finding.asset)}",
            f"**Severity:** {_SEV_EN[finding.severity]}",
            f"**Program:** {session.program}",
            "",
            "## Description",
            _field(finding.evidence),
            "",
            "## Impact",
            _field(finding.impact),
            "",
            "## Steps to Reproduce",
            _field(finding.steps),
            "",
            "## Suggested Remediation",
            _field(finding.remediation),
        ]
    else:  # hackerone (padrão)
        lines += [
            f"# {finding.title or '[PREENCHER: título]'}",
            "",
            "## Resumo",
            f"Programa: {session.program}  ",
            f"Ativo afetado: {_field(finding.asset)}  ",
            f"Severidade sugerida: {_SEV_LABEL[finding.severity]}"
            + (f" — {finding.severity_justification}" if finding.severity_justification else " — [PREENCHER: justificativa]"),
            "",
            "## Impacto",
            _field(finding.impact),
            "",
            "## Passos para reproduzir",
            _field(finding.steps),
            "",
            "## Evidência",
            _field(finding.evidence),
            "",
            "## Remediação sugerida",
            _field(finding.remediation),
        ]

    if session.evidence:
        lines += ["", "## Evidências da sessão"] + [f"- {e}" for e in session.evidence]
    if missing:
        lines += ["", "---", "⚠️ **Checklist antes de enviar — ainda falta:**"]
        lines += [f"- [ ] {item}" for item in missing]
    else:
        lines += ["", "---", "✅ Checklist de evidência completo. Revise o escopo antes de enviar."]
    return "\n".join(lines) + "\n"


def session_report(session: Session, platform: str = "hackerone") -> str:
    """Relatório com todos os achados da sessão (ou aviso se não houver)."""
    if not session.findings:
        return (f"# {session.program}\n\nNenhum achado registrado ainda. "
                "Adicione com /achado antes de gerar o relatório.\n")
    parts = [finding_report(session, f, platform) for f in session.findings]
    return "\n\n---\n\n".join(parts)
