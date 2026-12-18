"""Testes do VexorGPT v2 — tudo com mock, sem Ollama real nem rede."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from vexorgpt.brains import BrainError, Brains
from vexorgpt.cli import App
from vexorgpt.config import Config
from vexorgpt.health import run_health
from vexorgpt.knowledge import relevant_snippets
from vexorgpt.prompts import build_system_prompt, max_tokens_for
from vexorgpt.report import evidence_checklist, session_report
from vexorgpt.scope import check_scope, matches, normalize_host
from vexorgpt.session import Finding, Session, SessionStore


class ScopeTest(unittest.TestCase):
    def test_wildcard_covers_subdomain_not_apex(self):
        self.assertTrue(matches("api.exemplo.com", "*.exemplo.com"))
        self.assertTrue(matches("a.b.exemplo.com", "*.exemplo.com"))
        self.assertFalse(matches("exemplo.com", "*.exemplo.com"))

    def test_exact_only(self):
        self.assertTrue(matches("exemplo.com", "exemplo.com"))
        self.assertFalse(matches("api.exemplo.com", "exemplo.com"))

    def test_out_of_scope_wins(self):
        v = check_scope("https://admin.exemplo.com/login",
                        ["*.exemplo.com"], ["admin.exemplo.com"])
        self.assertEqual(v.status, "fora")
        self.assertFalse(v.allowed)

    def test_inside_and_unknown_and_invalid(self):
        self.assertEqual(check_scope("api.exemplo.com:8443/x",
                                     ["*.exemplo.com"], []).status, "dentro")
        self.assertEqual(check_scope("outro.com", ["*.exemplo.com"], []).status,
                         "indefinido")
        self.assertEqual(check_scope("não é host", ["*.exemplo.com"], []).status,
                         "invalido")
        self.assertEqual(check_scope("api.exemplo.com", [], []).status, "indefinido")

    def test_normalize(self):
        self.assertEqual(normalize_host("HTTPS://User@API.Exemplo.com:443/a?b=1"),
                         "api.exemplo.com")


class SessionTest(unittest.TestCase):
    def test_save_load_roundtrip(self):
        with tempfile.TemporaryDirectory() as td:
            store = SessionStore(td)
            s = store.load_or_create("Programa Teste", "hackerone")
            self.assertTrue(s.add_scope("dentro", "*.exemplo.com"))
            self.assertFalse(s.add_scope("dentro", "*.exemplo.com"))  # dedupe
            s.add_scope("fora", "admin.exemplo.com")
            s.add_hypothesis("IDOR no /api/users/{id}")
            s.add_finding(Finding(title="IDOR em perfil", severity="alta",
                                  asset="api.exemplo.com", evidence="req/resp"))
            store.save(s)
            loaded = store.load("Programa Teste")
            self.assertEqual(loaded.scope_in, ["*.exemplo.com"])
            self.assertEqual(loaded.findings[0].severity, "alta")
            self.assertEqual(store.list_programs(), ["Programa Teste"])

    def test_scope_move_between_lists(self):
        s = Session(program="X")
        s.add_scope("dentro", "a.exemplo.com")
        s.add_scope("fora", "a.exemplo.com")
        self.assertEqual(s.scope_in, [])
        self.assertEqual(s.scope_out, ["a.exemplo.com"])


class ReportTest(unittest.TestCase):
    def _session(self):
        s = Session(program="Prog", platform="hackerone")
        s.add_finding(Finding(
            title="IDOR em perfil", severity="alta", asset="api.exemplo.com",
            evidence="GET /users/2 retornou dado de outra conta de teste",
            impact="leitura de perfil alheio", steps="1. login conta A\n2. trocar ID",
            remediation="checar dono do objeto no servidor",
            severity_justification="usuário comum, sem interação da vítima"))
        return s

    def test_complete_report_has_no_placeholders(self):
        text = session_report(self._session(), "hackerone")
        self.assertIn("IDOR em perfil", text)
        self.assertNotIn("[PREENCHER]", text)
        self.assertIn("Checklist de evidência completo", text)

    def test_incomplete_finding_lists_missing(self):
        f = Finding(title="Algo estranho")
        missing = evidence_checklist(f)
        self.assertTrue(any("evidência" in m for m in missing))
        s = Session(program="Prog")
        s.add_finding(f)
        self.assertIn("[PREENCHER]", session_report(s, "bugcrowd"))

    def test_empty_session_report(self):
        self.assertIn("Nenhum achado", session_report(Session(program="Prog")))


def fake_transport_factory(calls, fail_urls=()):
    def transport(url, payload, headers, timeout):
        calls.append({"url": url, "payload": payload, "headers": headers})
        if any(f in url for f in fail_urls):
            raise BrainError(f"falha simulada em {url}")
        if "11434" in url or "/api/chat" in url:
            return {"message": {"content": "resposta local"}}
        return {"choices": [{"message": {"content": "resposta da API"}}]}
    return transport


class BrainsTest(unittest.TestCase):
    def _brains(self, calls, deep="", env=None, fail_urls=()):
        config = Config(fast_model="vexor", deep_model=deep)
        return Brains(config, transport=fake_transport_factory(calls, fail_urls),
                      env=env or {})

    def test_chat_uses_fast_local_with_short_limit(self):
        calls = []
        reply = self._brains(calls, deep="groq:modelo-x",
                             env={"GROQ_API_KEY": "x"}).ask(
            [{"role": "user", "content": "oi"}], task="chat")
        self.assertEqual(reply.brain, "rapido")
        self.assertFalse(reply.external)
        self.assertEqual(calls[0]["payload"]["options"]["num_predict"], 512)

    def test_report_uses_deep_external_with_long_limit_and_warning(self):
        calls = []
        reply = self._brains(calls, deep="groq:modelo-x",
                             env={"GROQ_API_KEY": "x"}).ask(
            [{"role": "user", "content": "relatório"}], task="relatorio")
        self.assertEqual(reply.brain, "profundo")
        self.assertTrue(reply.external)
        self.assertEqual(calls[0]["payload"]["max_tokens"], 4096)
        self.assertTrue(any("sai da sua máquina" in n for n in reply.notices))

    def test_deep_not_configured_falls_back_with_notice(self):
        calls = []
        reply = self._brains(calls, deep="").ask(
            [{"role": "user", "content": "hipóteses"}], task="hipoteses")
        self.assertEqual(reply.brain, "rapido")
        self.assertTrue(any("não configurado" in n for n in reply.notices))

    def test_deep_failure_falls_back_to_fast(self):
        calls = []
        reply = self._brains(calls, deep="groq:modelo-x",
                             env={"GROQ_API_KEY": "x"},
                             fail_urls=("groq.com",)).ask(
            [{"role": "user", "content": "hipóteses"}], task="hipoteses")
        self.assertEqual(reply.brain, "rapido")
        self.assertEqual(reply.text, "resposta local")
        self.assertTrue(any("falhou" in n for n in reply.notices))

    def test_missing_api_key_falls_back(self):
        calls = []
        reply = self._brains(calls, deep="groq:modelo-x", env={}).ask(
            [{"role": "user", "content": "hipóteses"}], task="hipoteses")
        self.assertEqual(reply.brain, "rapido")

    def test_fast_failure_raises_honest_error(self):
        calls = []
        with self.assertRaises(BrainError) as ctx:
            self._brains(calls, fail_urls=("11434",)).ask(
                [{"role": "user", "content": "oi"}], task="chat")
        self.assertIn("saude", str(ctx.exception))

    def test_deep_local_model_is_not_external(self):
        calls = []
        reply = self._brains(calls, deep="qwen3:8b").ask(
            [{"role": "user", "content": "hipóteses"}], task="hipoteses")
        self.assertEqual(reply.brain, "profundo")
        self.assertFalse(reply.external)
        self.assertEqual(calls[0]["payload"]["model"], "qwen3:8b")


class PromptKnowledgeTest(unittest.TestCase):
    def test_output_limits_by_task(self):
        self.assertLess(max_tokens_for("chat"), max_tokens_for("relatorio"))

    def test_knowledge_only_when_relevant(self):
        self.assertTrue(relevant_snippets("achei um IDOR trocando o id"))
        self.assertEqual(relevant_snippets("bom dia, tudo bem?"), [])
        prompt = build_system_prompt("validar", "Programa: X", "validar IDOR")
        self.assertIn("VexorGPT", prompt)
        self.assertIn("Programa: X", prompt)


class HealthTest(unittest.TestCase):
    def test_health_without_ollama_explains_fix(self):
        with tempfile.TemporaryDirectory() as td:
            config = Config(sessions_dir=Path(td))
            checks = run_health(config, env={}, ollama_models=lambda host: None)
            by_name = {c.name: c for c in checks}
            self.assertFalse(by_name["Ollama"].ok)
            self.assertIn("ollama", by_name["Ollama"].fix.lower())
            self.assertFalse(by_name["Modelo rápido"].ok)

    def test_health_all_ok(self):
        with tempfile.TemporaryDirectory() as td:
            config = Config(deep_model="groq:modelo-x", sessions_dir=Path(td))
            checks = run_health(config, env={"GROQ_API_KEY": "x"},
                                ollama_models=lambda host: ["vexor:latest"])
            self.assertTrue(all(c.ok for c in checks))


class CliTest(unittest.TestCase):
    def test_guided_commands_end_to_end(self):
        with tempfile.TemporaryDirectory() as td:
            config = Config(sessions_dir=Path(td))
            out = []
            app = App(config, brains=Brains(config, transport=fake_transport_factory([])),
                      out=out.append, ask=lambda prompt="": "n")
            app.handle_command("/programa Prog Teste hackerone")
            app.handle_command("/escopo dentro *.exemplo.com")
            app.handle_command("/escopo fora admin.exemplo.com")
            app.handle_command("/check api.exemplo.com")
            app.handle_command("/check admin.exemplo.com")
            app.handle_command("/achado IDOR em perfil | alta | api.exemplo.com | req/resp")
            app.handle_command("/validar")
            app.handle_command("/relatorio")
            text = "\n".join(out)
            self.assertIn("dentro do escopo", text)
            self.assertIn("fora de escopo", text)
            self.assertIn("IDOR em perfil", text)
            saved = json.loads((Path(td) / "prog-teste.json").read_text(encoding="utf-8"))
            self.assertEqual(saved["findings"][0]["title"], "IDOR em perfil")


if __name__ == "__main__":
    unittest.main()
