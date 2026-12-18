# VexorGPT v2

Copiloto local de **bug bounty autorizado**: organiza programa e escopo,
registra hipóteses/achados/evidências, valida se a evidência está completa
e gera relatório Markdown no formato HackerOne/Bugcrowd.

> ⚠️ **Uso só autorizado.** Use apenas em programas de bug bounty, labs ou
> ativos seus, dentro do escopo publicado. Fora de escopo = não testar.
> O VexorGPT **não roda scan** por você e não executa comandos no alvo:
> quem testa é você, na sua conta, dentro das regras do programa.

## Por que a v2 (o que mudou do IrisGPT)

A v1 abria, mas era lenta e rasa: modelo pequeno (qwen3:4b) em CPU para
tudo, prompt genérico, sem sessão por programa e relatório cortado.
A v2 corrige com:

- **Dois cérebros:** rápido local (Ollama) para conversa/triagem e profundo
  (API Groq/Mistral/OpenRouter ou modelo local maior) para hipóteses,
  validação e relatório — com aviso quando o texto sai da máquina e
  fallback claro para o local se o profundo falhar.
- **Limite de saída por tarefa:** curto no chat (512 tokens), longo no
  relatório (4096). Nada de relatório cortado no meio.
- **Sessão por programa** salva em `sessions/<programa>.json`: escopo
  dentro/fora, hipóteses, achados e evidências.
- **Ferramentas determinísticas em código** (não na cabeça do modelo):
  checagem de escopo por domínio/wildcard, gerador de relatório e
  checklist de evidência. O que falta vira `[PREENCHER]`, nunca é inventado.
- **Base de conhecimento curta** (IDOR, XSS, SSRF, SQLi, auth, upload,
  lógica, severidade, relatório, escopo) injetada só quando relevante.
- **Healthcheck de um comando** que explica o que falta sem travar.

## Instalação

Pré-requisitos: Python 3.10+ e [Ollama](https://ollama.com).

```bash
ollama pull qwen3:4b
ollama create vexor -f Modelfile
python -m vexorgpt saude   # confere se está tudo de pé
python -m vexorgpt         # abre o chat
```

No Windows: `vexor.bat`. Sem dependências além da biblioteca padrão.

### Cérebro profundo (opcional, recomendado para relatório)

Defina nas variáveis de ambiente (nunca no código):

```bash
# Via API (o texto sai da sua máquina — o VexorGPT avisa e pede confirmação)
VEXOR_DEEP_MODEL=groq:<modelo>        # ou mistral:<modelo> / openrouter:<modelo>
GROQ_API_KEY=<sua chave>              # ou MISTRAL_API_KEY / OPENROUTER_API_KEY

# Ou modelo local maior (100% na sua máquina, precisa de RAM/GPU)
VEXOR_DEEP_MODEL=qwen3:8b
```

Sem cérebro profundo, tudo roda no modelo local — funciona, mas hipóteses
e relatórios ficam mais rasos. `VEXOR_ALLOW_EXTERNAL=1` dispensa a
confirmação de API a cada sessão.

## Uso

```
/programa Nome do Programa hackerone
/escopo dentro *.exemplo.com
/escopo dentro exemplo.com
/escopo fora admin.exemplo.com
/check api.exemplo.com          → ✅ dentro do escopo
/check admin.exemplo.com        → ⛔ fora de escopo. Não testar.
/hipotese IDOR no /api/users/{id} trocando o ID
/achado IDOR em perfil | alta | api.exemplo.com | GET /users/2 retornou dado da outra conta de teste
/validar                        → checklist do que falta para enviar
/relatorio                      → Markdown pronto para revisar e colar
/modo hipoteses                 → conversa focada (usa cérebro profundo no auto)
/cerebro rapido|profundo|auto
/saude
/ajuda
```

Sem abrir o chat:

```bash
python -m vexorgpt saude
python -m vexorgpt escopo "Nome do Programa" api.exemplo.com
python -m vexorgpt relatorio "Nome do Programa" hackerone relatorio.md
```

Regras de escopo: `exemplo.com` casa só com o domínio raiz;
`*.exemplo.com` casa com subdomínios, **não** com a raiz; item de
"fora" sempre vence item de "dentro".

## Testes

```bash
python -m unittest discover -s tests -v
```

Os testes usam mock do modelo: não precisam de Ollama nem de rede.
Cobrem escopo, sessão, relatório/checklist, roteamento rápido/profundo,
fallback, aviso de API externa e healthcheck.

## Limites honestos

- O modelo local pequeno continua pequeno: ele organiza, sugere hipóteses
  e ajuda a escrever, mas **não confirma vulnerabilidade**. Quem confirma
  é o seu teste manual dentro do escopo.
- A qualidade do cérebro profundo depende do modelo/chave que você configurar.
- Sessões ficam em JSON na sua máquina (`sessions/`, fora do Git por padrão).
  Não cole segredo, token ou dado pessoal de terceiros nas sessões nem no chat.
- Sem streaming nesta versão: a resposta chega inteira. Em CPU, pergunta
  longa no modelo local ainda demora — é para isso que existe o cérebro profundo.

## Estrutura

```
vexorgpt/
  cli.py        interface e comandos guiados
  brains.py     roteamento rápido/profundo + fallback
  config.py     variáveis de ambiente
  prompts.py    prompts enxutos por modo + limite por tarefa
  knowledge.py  base curta curada
  session.py    sessão por programa (JSON)
  scope.py      checagem de escopo determinística
  report.py     relatório HackerOne/Bugcrowd + checklist
  health.py     healthcheck/setup
tests/          testes com mock
Modelfile       modelo local "vexor" (qwen3:4b)
```
