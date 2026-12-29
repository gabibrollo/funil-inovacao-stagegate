"""Página pública do Funil de Inovação. Para abrir: streamlit run streamlit_app.py

A avaliação e o desenho são os de funil.py; aqui ficam só a tela e os limites de uso.
"""

import os
import threading
from datetime import datetime, timedelta, timezone

import streamlit as st

import funil

# A página é aberta e usa a chave do dono: estes limites seguram o custo.
AVALIACOES_POR_DIA = 3  # somando todos os visitantes
MAX_INICIATIVAS = 6
MAX_NOME = 80
MAX_DESCRICAO = 300

BRASILIA = timezone(timedelta(hours=-3))


class CotaDiaria:
    """Conta as avaliações do dia. Fica em memória: zera se o servidor reiniciar."""

    def __init__(self):
        self.trava = threading.Lock()
        self.dia = None
        self.usadas = 0

    def _virar_dia(self):
        hoje = datetime.now(BRASILIA).date()
        if hoje != self.dia:
            self.dia, self.usadas = hoje, 0

    def restantes(self):
        with self.trava:
            self._virar_dia()
            return AVALIACOES_POR_DIA - self.usadas

    def reservar(self):
        """Gasta uma avaliação; devolve False se o dia já esgotou."""
        with self.trava:
            self._virar_dia()
            if self.usadas >= AVALIACOES_POR_DIA:
                return False
            self.usadas += 1
            return True


@st.cache_resource
def cota_diaria():
    return CotaDiaria()  # uma só para todos os visitantes


def carregar_chave():
    """Usa st.secrets; sem ele (uso local), funil.py lê o .env."""
    try:
        os.environ["ANTHROPIC_API_KEY"] = st.secrets["ANTHROPIC_API_KEY"]
    except (KeyError, FileNotFoundError):
        pass


def carregar_exemplo():
    st.session_state["texto"] = funil.INICIATIVAS.strip()


def problema_no_texto(iniciativas):
    """Devolve a mensagem do primeiro problema encontrado, ou None."""
    if not iniciativas:
        return "Escreva pelo menos uma iniciativa ou carregue o exemplo."
    if len(iniciativas) > MAX_INICIATIVAS:
        return f"São {len(iniciativas)} iniciativas; o limite é {MAX_INICIATIVAS} por avaliação."
    for numero, i in enumerate(iniciativas, 1):
        if not i["nome"] or not i["descricao"]:
            return f"Linha {numero}: use o formato nome | descrição."
        if len(i["nome"]) > MAX_NOME or len(i["descricao"]) > MAX_DESCRICAO:
            return f"Linha {numero}: use até {MAX_NOME} letras no nome e {MAX_DESCRICAO} na descrição."
    return None


def avaliar(iniciativas):
    problema = problema_no_texto(iniciativas)
    if problema:
        st.warning(problema)
        return
    if not cota_diaria().reservar():
        st.warning("As avaliações de hoje acabaram. Volte amanhã.")
        return
    carregar_chave()
    try:
        with st.spinner(f"Avaliando {len(iniciativas)} iniciativa(s). Pode levar meio minuto..."):
            st.session_state["avaliacoes"] = funil.avaliar_todas(iniciativas)
    except funil.ErroFunil as erro:
        st.error(str(erro))


st.set_page_config(page_title="Funil de Inovação", layout="wide")
st.title("Funil de Inovação: Stage-Gate + TRL")
st.write("Descreva suas iniciativas. A IA indica o estágio no funil, a maturidade da tecnologia "
         "(TRL) e se vale avançar, segurar ou matar.")

with st.expander("Como funciona"):
    st.markdown(f"""
**Método**
- **Stage-Gate:** a iniciativa passa por 5 estágios (ideação, conceito, desenvolvimento, piloto, escala). \
Entre eles há *gates*, em que se decide avançar, segurar ou matar.
- **TRL, de 1 a 9:** mede só a maturidade da tecnologia, da ideia (1) ao uso comprovado em operação (9).
- O Claude Haiku avalia cada iniciativa separadamente. O código apenas desenha o resultado.

**Limites**
- É uma análise a validar, não uma decisão final. Ela se baseia só no texto que você escreve, sem pesquisa na web, \
e pode mudar de uma rodada para outra.
- São {AVALIACOES_POR_DIA} avaliações por dia, somando todos os visitantes, com até {MAX_INICIATIVAS} iniciativas cada.

**Dados**
- O exemplo é fictício. O que você digita é enviado à API da Anthropic para a avaliação, e este app não grava \
em arquivo nem em banco. **Não cole dados confidenciais ou pessoais.**
""")

st.button("Carregar exemplo", on_click=carregar_exemplo)
texto = st.text_area(
    f"Iniciativas, uma por linha: nome | descrição (até {MAX_INICIATIVAS})",
    key="texto",
    height=220,
    placeholder="Chatbot de atendimento | Piloto com 200 clientes há 2 meses; resolveu 60% das dúvidas sozinho",
    help="Conte o que já foi feito e os resultados que existem. É nisso que a IA se baseia.",
)

if st.button("Avaliar", type="primary"):
    avaliar(funil.separar_iniciativas(texto))
st.caption(f"Avaliações restantes hoje: {cota_diaria().restantes()} de {AVALIACOES_POR_DIA}")

if "avaliacoes" in st.session_state:
    # gerar_html escapa todo texto do usuário e da IA, então é seguro no iframe.
    pagina = funil.gerar_html(st.session_state["avaliacoes"])
    st.iframe(pagina, alt="Funil com as iniciativas por estágio e tabela de avaliação")
    st.download_button("Baixar resultado (HTML)", pagina, "funil.html", "text/html", on_click="ignore")
