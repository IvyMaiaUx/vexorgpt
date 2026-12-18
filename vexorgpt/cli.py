"""Interface do VexorGPT: chat guiado por comandos simples + subcomandos.

    python -m vexorgpt              # chat interativo
    python -m vexorgpt saude        # healthcheck
    python -m vexorgpt escopo <programa> <host>
    python -m vexorgpt relatorio <programa> [hackerone|bugcrowd] [arquivo.md]
"""
from __future__ import annotations

import sys
from pathlib import Path

from .brains import BrainError, Brains
from .config import Config, is_external
from .health import format_health, run_health
from .prompts import MODES, build_system_prompt
from .report import evidence_checklist, session_report
from .scope import check_scope
from .session import Finding, Session, SessionStore

BANNER = r"""
 __     __            ____ ____ _____
 \ \   / /____  _____/ ___|  _ \_   _|
  \ \ / / _ \ \/ / _ \ |  _| |_) || |
   \ V /  __/>  < (_) | |_| |  __/ | |
    \_/ \___/_/\_\___/ \____|_|    |_|
  VexorGPT v2 — copiloto local de bug bounty autorizado
  /ajuda para comandos · /sair para encerrar
"""

HELP = """Comandos:
  /programa <nome> [hackerone|bugcrowd]   abre/cria a sessão do programa
  /programas                              lista sessões salvas
  /escopo dentro|fora <domínio>           cadastra item de escopo (*.dominio ok)
  /check <host ou URL>                    este alvo está dentro do escopo?
  /hipotese <texto>                       registra hipótese
  /achado título | severidade | ativo | evidência
  /evidencia <texto>                      registra evidência da sessão
  /validar                                checklist do último achado
  /relatorio [hackerone|bugcrowd]         gera relatório Markdown da sessão
  /sessao                                 mostra a sessão atual
  /modo geral|escopo|hipoteses|validar|relatorio|appsec|recon|blueteam
  /cerebro auto|rapido|profundo           qual cérebro responde
  /saude                                  checagem de setup
  /limpar                                 esquece o histórico do chat
  /sair
Qualquer outra coisa é conversa com o modelo. Tarefa longa (hipóteses,
relatório) usa o cérebro profundo no modo auto, se configurado."""


class App:
    def __init__(self, config: Config | None = None, brains: Brains | None = None,
                 out=print, ask=input):
        self.config = config or Config.from_env()
        self.brains = brains or Brains(self.config)
        self.store = SessionStore(self.config.sessions_dir)
        self.session: Session | None = None
        self.mode = "geral"
        self.brain_pref = "auto"
        self.history: list[dict] = []
        self.external_confirmed = self.config.allow_external
        self.out = out
        self.ask = ask

    # -- util -------------------------------------------------------------
    def _save(self):
        if self.session:
            self.store.save(self.session)

    def _need_session(self) -> bool:
        if not self.session:
            self.out("Nenhuma sessão aberta. Use /programa <nome> primeiro.")
            return False
        return True

    def task_for_mode(self) -> str:
        return {"hipoteses": "hipoteses", "validar": "validar",
                "relatorio": "relatorio", "escopo": "triagem"}.get(self.mode, "chat")

    # -- comandos -----------------------------------------------------------
    def handle_command(self, line: str) -> bool:
        """Retorna False para encerrar."""
        parts = line.strip().split(maxsplit=1)
        cmd = parts[0].lower()
        arg = parts[1].strip() if len(parts) > 1 else ""

        if cmd in ("/sair", "/exit", "/quit"):
            return False
        if cmd == "/ajuda":
            self.out(HELP)
        elif cmd == "/saude":
            self.out(format_health(run_health(self.config)))
        elif cmd == "/limpar":
            self.history = []
            self.out("Histórico do chat limpo (sessão do programa continua salva).")
        elif cmd == "/programas":
            names = self.store.list_programs()
            self.out("\n".join(f"- {n}" for n in names) or "Nenhuma sessão salva ainda.")
        elif cmd == "/programa":
            if not arg:
                self.out("Uso: /programa <nome> [hackerone|bugcrowd]")
            else:
                tokens = arg.rsplit(maxsplit=1)
                platform = ""
                name = arg
                if len(tokens) == 2 and tokens[1].lower() in ("hackerone", "bugcrowd"):
                    name, platform = tokens[0], tokens[1].lower()
                self.session = self.store.load_or_create(name, platform)
                self.out(f"Sessão aberta: {self.session.program}"
                         + (f" ({self.session.platform})" if self.session.platform else "")
                         + f" · escopo dentro: {len(self.session.scope_in)}"
                         + f" · achados: {len(self.session.findings)}")
        elif cmd == "/escopo":
            if self._need_session():
                bits = arg.split(maxsplit=1)
                if len(bits) == 2 and bits[0].lower() in ("dentro", "fora"):
                    added = self.session.add_scope(bits[0].lower(), bits[1])
                    self._save()
                    self.out("Escopo atualizado." if added else "Já estava cadastrado (ou item inválido).")
                else:
                    self.out("Uso: /escopo dentro *.exemplo.com  |  /escopo fora admin.exemplo.com")
        elif cmd == "/check":
            if self._need_session() and arg:
                verdict = check_scope(arg, self.session.scope_in, self.session.scope_out)
                self.out(str(verdict))
            elif not arg:
                self.out("Uso: /check <host ou URL>")
        elif cmd == "/hipotese":
            if self._need_session() and arg:
                self.session.add_hypothesis(arg)
                self._save()
                self.out(f"Hipótese registrada ({len(self.session.hypotheses)} no total).")
        elif cmd == "/achado":
            if self._need_session():
                fields = [f.strip() for f in arg.split("|")]
                if not fields or not fields[0]:
                    self.out("Uso: /achado título | severidade | ativo | evidência")
                else:
                    finding = Finding(
                        title=fields[0],
                        severity=fields[1] if len(fields) > 1 else "media",
                        asset=fields[2] if len(fields) > 2 else "",
                        evidence=fields[3] if len(fields) > 3 else "")
                    self.session.add_finding(finding)
                    self._save()
                    missing = evidence_checklist(finding)
                    self.out(f"Achado registrado: {finding.title} [{finding.severity}]"
                             + (f"\nAinda falta: {'; '.join(missing)}" if missing
                                else "\nChecklist completo."))
        elif cmd == "/evidencia":
            if self._need_session() and arg:
                self.session.add_evidence(arg)
                self._save()
                self.out("Evidência registrada.")
        elif cmd == "/validar":
            if self._need_session():
                if not self.session.findings:
                    self.out("Nenhum achado ainda. Registre com /achado.")
                else:
                    last = self.session.findings[-1]
                    missing = evidence_checklist(last)
                    self.out(f"Checklist de '{last.title}':"
                             + ("\n" + "\n".join(f"- [ ] {m}" for m in missing)
                                if missing else "\n✅ completo, pronto para revisar e enviar."))
        elif cmd == "/relatorio":
            if self._need_session():
                platform = arg.lower() if arg.lower() in ("hackerone", "bugcrowd") else ""
                self.out(session_report(self.session, platform or "hackerone"))
        elif cmd == "/sessao":
            if self._need_session():
                s = self.session
                self.out(f"Programa: {s.program} ({s.platform or 'plataforma não informada'})\n"
                         f"Dentro: {', '.join(s.scope_in) or '—'}\n"
                         f"Fora: {', '.join(s.scope_out) or '—'}\n"
                         f"Hipóteses: {len(s.hypotheses)} · Achados: {len(s.findings)} · "
                         f"Evidências: {len(s.evidence)}")
        elif cmd == "/modo":
            if arg.lower() in MODES:
                self.mode = arg.lower()
                self.out(f"Modo: {self.mode} — {MODES[self.mode]}")
            else:
                self.out("Modos: " + ", ".join(MODES))
        elif cmd == "/cerebro":
            if arg.lower() in ("auto", "rapido", "profundo"):
                self.brain_pref = arg.lower()
                self.out(f"Cérebro: {self.brain_pref}"
                         + (f" (profundo = {self.config.deep_model or 'não configurado'})"
                            if self.brain_pref != "rapido" else
                            f" (local: {self.config.fast_model})"))
            else:
                self.out("Uso: /cerebro auto|rapido|profundo")
        else:
            self.out(f"Comando desconhecido: {cmd}. /ajuda lista os comandos.")
        return True

    # -- conversa -----------------------------------------------------------
    def chat(self, text: str) -> None:
        task = self.task_for_mode()
        brain, model, _ = self.brains.choose(task, self.brain_pref)
        if is_external(model) and not self.external_confirmed:
            answer = self.ask(
                f"⚠️ Isso vai para a API externa ({model}); o texto sai da sua máquina. "
                "Continuar? (s/n) ").strip().lower()
            if answer not in ("s", "sim", "y"):
                self.out("Cancelado. Use /cerebro rapido para ficar 100% local.")
                return
            self.external_confirmed = True

        summary = self.session.summary_for_prompt() if self.session else ""
        messages = [{"role": "system",
                     "content": build_system_prompt(self.mode, summary, text)}]
        messages += self.history[-10:]
        messages.append({"role": "user", "content": text})
        try:
            reply = self.brains.ask(messages, task=task, preference=self.brain_pref)
        except BrainError as e:
            self.out(f"❌ {e}")
            return
        for notice in reply.notices:
            self.out(notice)
        self.out(f"[{reply.brain} · {reply.model}] {reply.text}")
        self.history.append({"role": "user", "content": text})
        self.history.append({"role": "assistant", "content": reply.text})

    def run(self) -> None:
        self.out(BANNER)
        while True:
            try:
                line = self.ask("vexor> ").strip()
            except (EOFError, KeyboardInterrupt):
                self.out("\nAté mais.")
                return
            if not line:
                continue
            if line.startswith("/"):
                if not self.handle_command(line):
                    self.out("Até mais.")
                    return
            else:
                self.chat(line)


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    config = Config.from_env()
    store = SessionStore(config.sessions_dir)

    if argv and argv[0] == "saude":
        print(format_health(run_health(config)))
        return 0
    if argv and argv[0] == "escopo" and len(argv) >= 3:
        session = store.load(argv[1])
        if not session:
            print(f"Sessão '{argv[1]}' não encontrada em {config.sessions_dir}")
            return 1
        print(check_scope(argv[2], session.scope_in, session.scope_out))
        return 0
    if argv and argv[0] == "relatorio" and len(argv) >= 2:
        session = store.load(argv[1])
        if not session:
            print(f"Sessão '{argv[1]}' não encontrada em {config.sessions_dir}")
            return 1
        platform = argv[2] if len(argv) > 2 and argv[2] in ("hackerone", "bugcrowd") else "hackerone"
        text = session_report(session, platform)
        if len(argv) > 3:
            Path(argv[3]).write_text(text, encoding="utf-8")
            print(f"Relatório salvo em {argv[3]}")
        else:
            print(text)
        return 0
    if argv and argv[0] in ("-h", "--help", "ajuda"):
        print(__doc__)
        print(HELP)
        return 0
    App(config).run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
