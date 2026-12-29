# Funil de Inovação: Stage-Gate + TRL

Prova de conceito que avalia iniciativas de inovação com IA. Para cada uma, o Claude Haiku indica:

- o **estágio** no funil Stage-Gate (ideação, conceito, desenvolvimento, piloto ou escala);
- o **TRL**, de 1 a 9: a maturidade da tecnologia, com justificativa;
- a **recomendação** para o próximo gate (avançar, segurar ou matar), com motivo e condições.

O código desenha o funil e a tabela com as respostas.

## Como testar com os seus dados

1. Abra o app e escreva uma iniciativa por linha, no formato `nome | descrição`.
   Para só ver funcionando, clique em **Carregar exemplo**.
2. Na descrição, conte o que já foi feito e os resultados que existem. É nisso que a IA se baseia.
3. Clique em **Avaliar**.

Exemplo de linha:

```
Chatbot de atendimento | Piloto com 200 clientes há 2 meses; resolveu 60% das dúvidas sozinho
```

## Limites

- A recomendação é uma análise a validar, não uma decisão final.
- A IA usa só o texto informado, sem pesquisa na web. O resultado pode mudar de uma rodada para outra.
- São 3 avaliações por dia, somando todos os visitantes, com até 6 iniciativas cada.
  A contagem fica em memória e zera se o servidor reiniciar.

## Dados

As iniciativas de exemplo são fictícias. O texto digitado é enviado à API da Anthropic, e o app não o grava
em arquivo nem em banco. Não cole dados confidenciais ou pessoais.

## Rodar localmente

```
pip install -r requirements.txt
streamlit run streamlit_app.py
```

A chave vem de `ANTHROPIC_API_KEY`, em `.streamlit/secrets.toml` ou em um arquivo `.env` (modelo em `.env.example`).
Os dois ficam fora do repositório.

`python funil.py` avalia o exemplo pelo terminal e gera um PNG em `evidencias/`.
Ele precisa também de `pip install playwright` e do Microsoft Edge.

## Publicar no Streamlit Community Cloud

Aponte o app para `streamlit_app.py` e cadastre `ANTHROPIC_API_KEY` em **Settings > Secrets**.
