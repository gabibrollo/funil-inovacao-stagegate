"""Funil de Inovação (Stage-Gate + TRL) avaliado por IA.

Claude avalia cada iniciativa (estágio, TRL, recomendação); este código desenha.
A recomendação é análise a validar, não decisão final.

Usado pelo terminal (python funil.py, que também gera o PNG) e pela página (streamlit_app.py).
"""

import html
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import anthropic
from dotenv import load_dotenv

# ============================== EDITE AQUI ==============================

# Uma iniciativa por linha: nome | breve descrição. Exemplos fictícios.
# Descreva a evidência que existe hoje: é nela que a IA se baseia.
INICIATIVAS = """
Recomendação de produtos por IA | Ativa para todos os clientes da loja virtual há um ano; teste A/B mostrou 8% a mais de vendas por visita
Manutenção preditiva com sensores | Piloto em 2 das 12 linhas de produção há 4 meses; previu 7 de 9 falhas reais
Atendimento por holograma nas lojas | Piloto de 6 meses em 3 lojas; só 2% dos clientes usaram, a fila não diminuiu e o custo por loja dobrou
Embalagem biodegradável de algas | Amostras resistiram em laboratório; custa 4 vezes o plástico atual e ainda não passou por uma linha de envase
Rotas de entrega com computação quântica | Estudo teórico concluído; nenhum teste feito, e o otimizador clássico atual já atende à operação
Assistente de voz para o armazém | Ideia vinda de entrevistas com 15 operadores, que perdem tempo digitando com luvas; nada foi construído
"""

MODELO = "claude-haiku-5-5"

# ========================================================================

PASTA = Path(__file__).parent
ARQUIVO_HTML = PASTA / "funil.html"
ARQUIVO_PNG = PASTA / "evidencias" / "funil.png"

# (chave, nome, pergunta do gate de saída)
ESTAGIOS = [
    ("ideacao", "1. Ideação", "G1: há um problema que vale estudar?"),
    ("conceito", "2. Conceito", "G2: a solução merece investimento?"),
    ("desenvolvimento", "3. Desenvolvimento", "G3: está pronta para um teste real?"),
    ("piloto", "4. Piloto", "G4: vale lançar em escala?"),
    ("escala", "5. Escala", "G5: vira operação normal?"),
]
NOME_ESTAGIO = {chave: nome for chave, nome, _ in ESTAGIOS}

# chave: (ícone, rótulo). As cores ficam no CSS, em classes com o mesmo nome.
RECOMENDACOES = {
    "avancar": ("▲", "Avançar"),
    "segurar": ("❚❚", "Segurar"),
    "matar": ("✕", "Matar"),
}

INSTRUCOES = """Você avalia iniciativas de inovação em um funil Stage-Gate. \
Sua análise será validada por um comitê; ela não é a decisão final.

ESTÁGIO: onde a iniciativa está hoje, pelo trabalho já feito.
- ideacao: problema ou oportunidade identificados; nada construído nem estudado a fundo.
- conceito: solução em estudo técnico ou de negócio, no papel ou em prova de bancada.
- desenvolvimento: solução em construção ou em teste controlado, ainda sem usuários reais.
- piloto: em uso real, com escopo limitado.
- escala: em uso real amplo.

TRL: maturidade da tecnologia nesta aplicação, sem considerar o valor de negócio.
1 princípio observado; 2 conceito formulado; 3 prova de conceito; 4 validada em laboratório; \
5 validada em ambiente relevante; 6 protótipo demonstrado em ambiente relevante; \
7 protótipo demonstrado em ambiente operacional; 8 sistema completo e qualificado; \
9 comprovada em operação.

RECOMENDAÇÃO para o gate de saída do estágio atual:
- avancar: a evidência basta para justificar o próximo investimento, que é proporcional ao estágio.
- segurar: há potencial, mas falta uma evidência específica e obtenível.
- matar: a evidência contraria a premissa central, ou já existe alternativa melhor.

Regras:
- Use só os fatos da descrição. Não invente números, prazos nem resultados; se faltar \
um dado importante, diga que falta.
- As condições devem ser verificáveis. Se a recomendação for matar, liste o que \
precisaria mudar para reabrir a iniciativa.
- Escreva em português do Brasil, em frases curtas e diretas.
- Registre a avaliação chamando a ferramenta registrar_avaliacao uma única vez."""

FERRAMENTA = {
    "name": "registrar_avaliacao",
    "description": "Registra a avaliação de uma iniciativa no funil de inovação.",
    "strict": True,
    "input_schema": {
        "type": "object",
        "additionalProperties": False,
        "required": ["estagio", "trl", "justificativa_trl", "recomendacao", "motivo", "condicoes"],
        "properties": {
            "estagio": {"type": "string", "enum": list(NOME_ESTAGIO)},
            "trl": {"type": "integer", "enum": list(range(1, 10))},
            "justificativa_trl": {
                "type": "string",
                "description": "Por que este TRL e não o seguinte. No máximo 25 palavras.",
            },
            "recomendacao": {"type": "string", "enum": list(RECOMENDACOES)},
            "motivo": {
                "type": "string",
                "description": "Por que esta recomendação. No máximo 30 palavras.",
            },
            "condicoes": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Duas ou três condições verificáveis para passar o gate, com no máximo 15 palavras cada.",
            },
        },
    },
}


class ErroFunil(Exception):
    """Erro com mensagem pronta para mostrar ao usuário."""


# ------------------------------ IA: avalia ------------------------------

def separar_iniciativas(texto):
    iniciativas = []
    for linha in texto.strip().splitlines():
        if linha.strip():
            nome, _, descricao = linha.partition("|")
            iniciativas.append({"nome": nome.strip(), "descricao": descricao.strip()})
    return iniciativas


def avaliar(cliente, iniciativa):
    """Pede a avaliação de uma iniciativa e devolve os dados dela com a avaliação."""
    nome = iniciativa["nome"]
    resposta = cliente.messages.create(
        model=MODELO,
        max_tokens=6000,
        system=INSTRUCOES,
        # "auto" deixa o modelo raciocinar antes; forçar a ferramenta pularia essa etapa.
        tool_choice={"type": "auto", "disable_parallel_tool_use": True},
        output_config={"effort": "medium"},
        tools=[FERRAMENTA],
        messages=[{"role": "user", "content": f"Iniciativa: {nome}\nDescrição: {iniciativa['descricao']}"}],
    )
    if resposta.stop_reason != "tool_use":
        raise ErroFunil(f'Sem avaliação válida para "{nome}" (stop_reason: {resposta.stop_reason}). Rode de novo.')
    chamada = next(bloco for bloco in resposta.content if bloco.type == "tool_use")
    return {**iniciativa, **chamada.input}


def avaliar_todas(iniciativas):
    load_dotenv(PASTA / ".env")
    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise ErroFunil("Falta a chave. Copie .env.example para .env e preencha ANTHROPIC_API_KEY.")
    cliente = anthropic.Anthropic()
    try:
        # Uma chamada por iniciativa, em paralelo; map() mantém a ordem da lista.
        with ThreadPoolExecutor(max_workers=6) as executor:
            return list(executor.map(lambda i: avaliar(cliente, i), iniciativas))
    except anthropic.AuthenticationError as erro:
        raise ErroFunil("A API recusou a chave. Confira ANTHROPIC_API_KEY no .env.") from erro
    except anthropic.RateLimitError as erro:
        raise ErroFunil("Limite de uso da API atingido. Espere um pouco e rode de novo.") from erro
    except anthropic.APIStatusError as erro:
        # O detalhe vai só para o log: a mensagem de ErroFunil aparece na página pública.
        print(f"Erro da API: {erro.message}", file=sys.stderr)
        raise ErroFunil(f"Erro da API ({erro.status_code}). Tente de novo mais tarde.") from erro
    except anthropic.APIConnectionError as erro:
        raise ErroFunil(f"Sem conexão com a API: {erro.__cause__ or erro}") from erro


# ---------------------------- Código: desenha ----------------------------

CSS = """
* { box-sizing: border-box; margin: 0; }
body { max-width: 1400px; margin: 0 auto; padding: clamp(8px, 3vw, 40px); background: #fff; color: #191919;
       font: 15px/1.45 "Segoe UI", system-ui, sans-serif; }
h1 { font-size: 30px; }
h2 { font-size: 20px; margin: 36px 0 12px; }
.sub { color: #666; margin-top: 4px; }
.legenda { display: flex; gap: 24px; margin: 20px 0 16px; }
.avancar { --cor: #0aac23; --tinta: #fff; --fundo: #0b7f1c; }
.segurar { --cor: #fbb315; --tinta: #0b0b0b; --fundo: #fbb315; }
.matar { --cor: #dc3c3d; --tinta: #fff; --fundo: #c93031; }
.selo { display: inline-block; padding: 2px 10px; border-radius: 4px; white-space: nowrap;
        font-size: 13px; font-weight: 600; background: var(--fundo); color: var(--tinta); }
.estagio { margin: 0 auto; padding: 14px 72px 18px; min-height: 92px; background: #e9eff7;
           clip-path: polygon(0 0, 100% 0, calc(100% - 44px) 100%, 44px 100%); text-align: center; }
.estagio h3 { font-size: 16px; margin-bottom: 10px; }
.cartoes { display: flex; flex-wrap: wrap; justify-content: center; gap: 12px; }
.cartao { width: 250px; padding: 10px 12px; text-align: left; background: #fff;
          border-left: 6px solid var(--cor); border-radius: 4px; }
.cartao b { display: block; line-height: 1.3; margin-bottom: 8px; }
.cartao .linha { display: flex; justify-content: space-between; align-items: center; }
.vazio { color: #666; font-size: 14px; }
.gate { text-align: center; padding: 7px 0; font-size: 14px; color: #444; }
.gate i { font-style: normal; color: #257de0; margin-right: 6px; }
.rolagem { overflow-x: auto; }
table { width: 100%; min-width: 760px; border-collapse: collapse; }
th { text-align: left; font-size: 13px; color: #666; padding: 8px 12px; border-bottom: 2px solid #c2c2c2; }
td { vertical-align: top; padding: 14px 12px; border-bottom: 1px solid #e7e7e7; font-size: 14px; }
td p { margin-top: 6px; }
td ul { padding-left: 18px; }
.descricao { color: #666; }
.trl { display: flex; align-items: center; gap: 2px; }
.trl b { font-size: 18px; margin-right: 8px; }
.trl span { width: 13px; height: 10px; background: #e1e5ea; }
.trl span.cheio { background: #257de0; }
.aviso { margin-top: 24px; color: #444; font-size: 14px; }
@media (max-width: 640px) {
  .estagio { min-width: 260px; padding: 14px 20px 18px;
             clip-path: polygon(0 0, 100% 0, calc(100% - 14px) 100%, 14px 100%); }
  .cartao { width: 100%; }
}
"""


def esc(texto):
    return html.escape(str(texto))


def selo(recomendacao):
    icone, rotulo = RECOMENDACOES[recomendacao]
    return f'<span class="selo {recomendacao}">{icone} {rotulo}</span>'


def desenhar_funil(avaliacoes):
    partes = []
    for posicao, (chave, nome, gate) in enumerate(ESTAGIOS):
        cartoes = "".join(
            f'<div class="cartao {a["recomendacao"]}"><b>{esc(a["nome"])}</b>'
            f'<div class="linha"><span>TRL {a["trl"]}</span>{selo(a["recomendacao"])}</div></div>'
            for a in avaliacoes if a["estagio"] == chave
        ) or '<span class="vazio">Nenhuma iniciativa neste estágio</span>'
        largura = 100 - posicao * 10.6
        partes.append(
            f'<div class="estagio" style="width:{largura:.1f}%"><h3>{nome}</h3>'
            f'<div class="cartoes">{cartoes}</div></div>'
            f'<div class="gate"><i>◆</i>{gate}</div>'
        )
    return "".join(partes)


def desenhar_tabela(avaliacoes):
    linhas = []
    for a in avaliacoes:
        medidor = "".join(f'<span class="{"cheio" if n <= a["trl"] else ""}"></span>' for n in range(1, 10))
        condicoes = "".join(f"<li>{esc(c)}</li>" for c in a["condicoes"])
        linhas.append(
            f'<tr><td><b>{esc(a["nome"])}</b><p class="descricao">{esc(a["descricao"])}</p></td>'
            f'<td>{NOME_ESTAGIO[a["estagio"]]}</td>'
            f'<td><div class="trl"><b>{a["trl"]}</b>{medidor}</div><p>{esc(a["justificativa_trl"])}</p></td>'
            f'<td>{selo(a["recomendacao"])}<p>{esc(a["motivo"])}</p></td>'
            f"<td><ul>{condicoes}</ul></td></tr>"
        )
    return (
        '<div class="rolagem"><table><colgroup><col style="width:23%"><col style="width:12%"><col style="width:21%">'
        '<col style="width:21%"><col style="width:23%"></colgroup>'
        "<tr><th>Iniciativa</th><th>Estágio</th><th>TRL (1 a 9)</th><th>Recomendação</th>"
        f"<th>Condições para passar o gate (ou reabrir)</th></tr>{''.join(linhas)}</table></div>"
    )


def gerar_html(avaliacoes, origem="iniciativa(s)"):
    legenda = "".join(
        f"<span>{selo(chave)} {sum(a['recomendacao'] == chave for a in avaliacoes)}</span>"
        for chave in RECOMENDACOES
    )
    return f"""<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="utf-8"><title>Funil de Inovação</title><style>{CSS}</style></head>
<body>
<h1>Funil de Inovação: Stage-Gate + TRL</h1>
<p class="sub">{len(avaliacoes)} {origem}, avaliadas por {MODELO}</p>
<div class="legenda">{legenda}</div>
{desenhar_funil(avaliacoes)}
<h2>Avaliação por iniciativa</h2>
{desenhar_tabela(avaliacoes)}
<p class="aviso"><b>Análise de IA a validar, não decisão final.</b>
Estágio, TRL e recomendação se baseiam só na descrição curta de cada iniciativa.</p>
</body></html>"""


def renderizar_png(arquivo_html, arquivo_png):
    """Fotografa a página inteira com o Edge do Windows (não baixa outro navegador)."""
    from playwright.sync_api import sync_playwright  # só o terminal usa; a página roda sem ele

    arquivo_png.parent.mkdir(exist_ok=True)
    with sync_playwright() as p:
        navegador = p.chromium.launch(channel="msedge")
        pagina = navegador.new_page(viewport={"width": 1400, "height": 900}, device_scale_factor=2)
        pagina.goto(arquivo_html.as_uri())
        pagina.screenshot(path=arquivo_png, full_page=True)
        navegador.close()


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    iniciativas = separar_iniciativas(INICIATIVAS)
    print(f"Avaliando {len(iniciativas)} iniciativas com {MODELO}...")
    try:
        avaliacoes = avaliar_todas(iniciativas)
    except ErroFunil as erro:
        sys.exit(str(erro))
    for a in avaliacoes:
        print(f"- {a['nome']}: {NOME_ESTAGIO[a['estagio']]}, TRL {a['trl']}, {RECOMENDACOES[a['recomendacao']][1]}")
    ARQUIVO_HTML.write_text(gerar_html(avaliacoes, "iniciativas de exemplo (fictícias)"), encoding="utf-8")
    renderizar_png(ARQUIVO_HTML, ARQUIVO_PNG)
    print(f"\nHTML: {ARQUIVO_HTML}\nPNG:  {ARQUIVO_PNG}")


if __name__ == "__main__":
    main()
