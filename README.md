# Sumarização e simplificação de artigos científicos com LLMs

Projeto final de Processamento de Linguagem Natural (UBI, 2026/2027).

## Instalação

```
pip install -r requirements.txt
```

## Utilização

```
python main.py artigo.pdf --format topics --length short --level simple --lang pt ou python app.py e abrir o link 
```

| Opção | Valores |
|---|---|
| `--format` | `topics`, `paragraph`, `sections` |
| `--length` | `short`, `medium`, `long` |
| `--level` | `technical`, `simple` |
| `--lang` | `pt`, `en` |
| `--strategy` | `direct` (resume já em PT), `translate` (resume em EN e traduz) |
| `--model` | por defeito `openai/gpt-oss-120b` |

Os resumos ficam em `outputs/`. As respostas do modelo ficam em `.cache/`,
por isso repetir o mesmo pedido não gasta quota.

## Limites do plano gratuito da Groq

Cerca de 30 pedidos/min, 8000 tokens/min e 200 000 tokens/dia (confirma em
console.groq.com, página Limits). O `llm.py` respeita estes valores com um
limitador de ritmo e faz retry com espera nos erros 429, por isso artigos
longos demoram alguns minutos.

## Trocar de fornecedor

O cliente usa a API compatível com OpenAI. Para usar outro fornecedor, define
`LLM_BASE_URL`, `LLM_MODEL` e `LLM_API_KEY`. Por exemplo, Ollama local:
`LLM_BASE_URL=http://localhost:11434/v1`, `LLM_MODEL=llama3.1:8b`, `LLM_API_KEY=ollama`.

## Estrutura

- `loader.py`: lê PDF/TXT, limpa o texto e remove as referências.
- `chunking.py`: divide textos longos em pedaços.
- `prompts.py`: prompts construídos a partir das opções.
- `summarizer.py`: pipeline (direto, ou map-reduce para artigos longos).
- `llm.py`: cliente com cache, limite de ritmo e retry.
- `main.py`: interface de linha de comandos.
# Sumarização de Artigos Científicos

Projeto de PLN que resume e simplifica artigos científicos (PDF ou TXT) com um modelo de linguagem. Pode ser usado pela linha de comandos, numa aplicação web ou em lote.

## Instalação

Na pasta do projeto (Windows, PowerShell):

```powershell
python -m venv .venv      # só se a pasta .venv ainda não existir
.venv\Scripts\activate
python -m pip install -r requirements.txt
```

O `requirements.txt` deve incluir `flask`, `openai`, `pymupdf` e `python-dotenv`.

## Configuração

Criar um ficheiro `.env` na pasta do projeto:

```
GROQ_API_KEY=a_tua_chave
```

Variáveis opcionais: `LLM_MODEL` (por defeito `openai/gpt-oss-120b`), `LLM_BASE_URL` e `LLM_API_KEY` (outro fornecedor compatível com a API da OpenAI; nesse caso, não definir `GROQ_API_KEY`) e `LLM_REASONING_EFFORT` (por defeito `low`).

O `.env` não deve ser partilhado nem enviado para o Git.

## Utilização

### Aplicação web

```
python app.py
```

Abrir http://127.0.0.1:5000, escolher um PDF ou TXT (máximo 30 MB) e o nível de compressão. O resumo pode ser exportado em TXT.

### Linha de comandos

```
python main.py artigo.pdf --format topics --length short --lang pt
```

| Opção | Valores | Por defeito |
| --- | --- | --- |
| `--format` | `topics`, `paragraph`, `sections` | `topics` |
| `--length` | `short`, `medium`, `long` | `medium` |
| `--level` | `technical`, `simple` | `technical` |
| `--lang` | `pt`, `en` | `pt` |
| `--strategy` | `direct`, `translate` | `direct` |
| `--model` | nome do modelo | `LLM_MODEL` |
| `--chunk-chars` | número | `8000` |
| `--out` | pasta | `outputs` |

### Vários PDFs

```
python batch.py artigos
```

Resume os PDFs da pasta `artigos`, um a um, para `outputs/batch/`. Os que já têm resumo são ignorados, e os que falham são tentados de novo (até 3 rondas).

## Estrutura

| Ficheiro / pasta | Função |
| --- | --- |
| `app.py` | Servidor web (Flask) |
| `main.py` | Linha de comandos |
| `batch.py` | Processamento em lote |
| `loader.py` | Leitura e limpeza do texto, corte das referências |
| `chunking.py` | Divisão do texto em blocos |
| `prompts.py` | Instruções enviadas ao modelo |
| `summarizer.py` | Processo de sumarização |
| `llm.py` | Cliente da API, com cache, limite de ritmo e novas tentativas |
| `templates/`, `static/` | Interface web (HTML, CSS, JavaScript) |
| `uploads/` | Ficheiros temporários da aplicação web |
| `outputs/` | Resumos gerados |
| `.cache/` | Respostas do modelo já obtidas |

## Limitações

- Os limites da API (pedidos e tokens por minuto e por dia) tornam lentos os artigos longos.
- PDFs digitalizados, sem texto selecionável, não são suportados (não há OCR).
- Os resumos podem conter erros ou omissões: confirmar sempre no artigo original.