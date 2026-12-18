"""Base de conhecimento curta e curada.

Só o trecho relevante entra no prompt (máx. 2 tópicos), para o modelo
pequeno não gastar contexto com o que não foi perguntado.
"""
from __future__ import annotations

TOPICS: dict[str, dict] = {
    "idor": {
        "keywords": ["idor", "bola", "autorização de objeto", "trocar o id", "outro usuário"],
        "text": ("IDOR/BOLA: troque o ID do objeto por um de outra conta sua de teste e veja se o "
                 "servidor devolve dado alheio. Evidência boa: duas contas suas, request/response "
                 "dos dois lados, sem baixar dado de terceiros. Impacto depende do dado exposto."),
    },
    "xss": {
        "keywords": ["xss", "cross-site scripting", "script refletido", "stored xss"],
        "text": ("XSS: confirme execução no navegador (alert/domínio seu), não só reflexão no HTML. "
                 "Stored > reflected em impacto. Anote onde executa, quem visualiza e se há CSP "
                 "que realmente bloqueia. Evite payload destrutivo; prova mínima basta."),
    },
    "ssrf": {
        "keywords": ["ssrf", "server-side request", "url interna", "metadata"],
        "text": ("SSRF: prove que o servidor fez a requisição (callback no seu domínio/lab ou "
                 "resposta de serviço interno). Não acesse metadata de nuvem de produção além do "
                 "mínimo permitido pelo programa; impacto é o que o servidor alcança que você não alcança."),
    },
    "sqli": {
        "keywords": ["sql injection", "sqli", "injeção sql"],
        "text": ("SQLi: prova mínima e não destrutiva (diferença de resposta/tempo), sem extrair "
                 "banco inteiro. Registre parâmetro, tipo (blind/erro/union) e o que foi confirmado "
                 "vs. inferido. Nunca rode UPDATE/DELETE/DROP em produção."),
    },
    "auth": {
        "keywords": ["autenticação", "login", "sessão", "jwt", "oauth", "reset de senha", "2fa"],
        "text": ("Auth/sessão: teste reset de senha (token reutilizável/expira?), enumeração de "
                 "usuário, sessão que não invalida no logout/troca de senha, JWT sem verificação "
                 "de assinatura/alg. Evidência: fluxo completo com suas contas de teste."),
    },
    "upload": {
        "keywords": ["upload", "arquivo enviado", "rce"],
        "text": ("Upload: o que importa é o que acontece depois — o arquivo executa, é servido com "
                 "content-type perigoso, fica acessível sem auth? Prova com arquivo inofensivo seu; "
                 "não suba webshell em produção."),
    },
    "logica": {
        "keywords": ["lógica de negócio", "business logic", "cupom", "preço", "checkout", "race condition"],
        "text": ("Lógica de negócio: preço/quantidade negativos, cupom reutilizado, race condition "
                 "em saldo/resgate, pular etapa do fluxo. Impacto financeiro precisa de prova com "
                 "valor mínimo e conta sua; anote o estado antes/depois."),
    },
    "severidade": {
        "keywords": ["severidade", "cvss", "critica ou alta", "é alta", "é média"],
        "text": ("Severidade: quem explora (sem login? usuário comum? admin?), pré-requisitos, "
                 "interação da vítima, alcance (um usuário ou todos) e dado/ação obtida. "
                 "Justifique em 2 frases; severidade sem justificativa costuma ser rebaixada na triagem."),
    },
    "relatorio": {
        "keywords": ["relatório", "report", "como escrever", "triagem", "duplicado"],
        "text": ("Relatório bom: título = falha + onde; passos do zero que qualquer pessoa repete; "
                 "evidência mínima e clara; impacto demonstrado, não imaginado; remediação "
                 "verificável. Um achado por relatório. Leia as regras do programa antes de enviar."),
    },
    "escopo": {
        "keywords": ["escopo", "scope", "posso testar", "fora de escopo", "wildcard"],
        "text": ("Escopo: só teste o que o programa lista como dentro; wildcard *.dominio cobre "
                 "subdomínios, não o domínio raiz. Fora de escopo = não testar, mesmo achando falha. "
                 "Na dúvida, pergunte ao programa antes."),
    },
}


def relevant_snippets(text: str, limit: int = 2) -> list[str]:
    low = (text or "").lower()
    hits = [t["text"] for t in TOPICS.values()
            if any(k in low for k in t["keywords"])]
    return hits[:limit]
