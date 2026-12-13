# Sumarização e simplificação de artigos científicos com LLMs

Projeto final de Processamento de Linguagem Natural (UBI, 2026/2027).

Resume e simplifica artigos científicos (PDF ou TXT) com um modelo de linguagem. Pode ser usado de três formas: numa aplicação web (um artigo ou uma pasta inteira), pela linha de comandos ou em lote.

## Instalação

Na pasta do projeto (Windows, PowerShell):

```powershell
python -m venv .venv      # só se a pasta .venv ainda não existir
.venv\Scripts\activate
python -m pip install -r requirements.txt
```

O `requirements.txt` inclui `flask`, `openai`, `pymupdf` e `python-dotenv`.

## Configuração

O cliente (`llm.py`) usa a API compatível com a da OpenAI, por isso funciona com qualquer fornecedor que a suporte, como a Groq, ou com um modelo local no Ollama. A configuração faz-se num ficheiro `.env` na pasta do projeto, e **não há valores por defeito**: sem `LLM_BASE_URL` e `LLM_MODEL` o programa não arranca. O `.env` não deve ser partilhado nem enviado para o Git.

### Opção A: Ollama (modelo local, sem chave)

```
LLM_BASE_URL=http://localhost:11434/v1
LLM_MODEL=llama3.1:8b
```

A chave é opcional neste caso (assume-se `ollama`). O endereço tem de terminar em `/v1`. Antes de usar a aplicação:

1. Instalar o Ollama e descarregar o modelo: `ollama pull llama3.1:8b`.
2. Ter o Ollama a correr (aplicação aberta, ou `ollama serve` num terminal). Em `http://localhost:11434` deve aparecer "Ollama is running".

Se o Ollama não estiver a correr, ou o endereço estiver errado, o erro é `Falhou depois de 6 tentativas: Connection error`.

### Opção B: Groq (modelo remoto)

```
LLM_BASE_URL=https://api.groq.com/openai/v1
LLM_MODEL=openai/gpt-oss-120b
LLM_API_KEY=a_tua_chave
```

### Variáveis

| Variável | Função | Obrigatória |
| --- | --- | --- |
| `LLM_BASE_URL` | Endereço da API compatível com a da OpenAI | sim |
| `LLM_MODEL` | Nome do modelo | sim |
| `LLM_API_KEY` | Chave da API | sim, exceto com Ollama local |
| `LLM_REASONING_EFFORT` | Esforço de raciocínio, só para modelos `gpt-oss` (por defeito `low`) | não |

## Utilização

### Aplicação web

```
python app.py
```

Abrir http://127.0.0.1:5000. A página tem dois modos:

- **Artigo único:** escolher um PDF ou TXT (máximo 30 MB). O resumo aparece na página, com as métricas (palavras, taxa de compressão e tempo), e pode ser exportado em TXT.
- **Pasta de artigos:** escolher uma pasta com PDFs ou TXTs (máximo 30 MB cada, 500 MB no total). Os ficheiros são resumidos um a um em segundo plano, com barra de progresso e o estado de cada ficheiro. Cada resumo concluído pode ser lido na página, e todos podem ser descarregados num ZIP.

Nos dois modos é possível configurar:

| Opção | Valores | Por defeito |
| --- | --- | --- |
| Formato | `topics` (em tópicos), `paragraph` (num parágrafo), `sections` (por secções) | `topics` |
| Tamanho | `short`, `medium`, `long` | `medium` |
| Nível | `technical`, `simple` | `technical` |
| Língua | `pt`, `en` | `pt` |
| Estratégia | `direct`, `translate` | `translate` (artigo único), `direct` (pasta) |

O tamanho depende do formato: em tópicos é de 4–5, 8–10 ou 12–15 tópicos; num parágrafo, cerca de 100, 250 ou 500 palavras; por secções, cerca de 150, 300 ou 600 palavras no total.

As notas intermédias (*map* e *reduce*) são sempre escritas em inglês. A estratégia `direct` escreve o resumo final logo em português; a `translate` escreve-o em inglês e traduz no fim, o que faz mais uma chamada ao modelo. A estratégia só se aplica quando a língua é português.

Os resumos do modo pasta ficam em `outputs/batch/<id do trabalho>/`. Os trabalhos em curso ficam em memória: se o servidor for reiniciado, o progresso perde-se, mas os resumos já gerados continuam no disco.

### Linha de comandos

```
python main.py artigo.pdf --format topics --length short --level simple --lang pt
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

Os resumos ficam em `outputs/`.

### Vários ficheiros em lote

```
python batch.py artigos
```

Resume os PDFs e TXTs da pasta `artigos`, um a um, para `outputs/batch/`. Os que já têm resumo são ignorados, e os que falham são tentados de novo (até 3 rondas).

| Opção | Função | Por defeito |
| --- | --- | --- |
| `--out` | Pasta de destino | `outputs/batch` |
| `--length` | `short`, `medium` ou `long` | `short` |
| `--rpm` | Limite de pedidos por minuto | sem limite |
| `--tpm` | Limite de tokens por minuto | sem limite |
| `--rondas` | Tentativas por ficheiro | `3` |
| `--espera` | Segundos entre rondas | `120` |

## Como funciona

1. `loader.py` lê o PDF (PyMuPDF) ou TXT, junta palavras hifenizadas e linhas do mesmo parágrafo e corta a secção de referências se o título (*References*, *Bibliography* ou *Referências*) estiver numa linha própria nos últimos 40 % do texto.
2. `chunking.py` agrupa parágrafos em blocos de até 8000 caracteres. Um parágrafo maior é partido por frases e, em último caso, cortado à força.
3. Se há um só bloco, o resumo é pedido diretamente. Se há vários, cada bloco gera notas (*map*), as notas são fundidas por grupos até caberem num bloco (no máximo 3 rondas) e o resumo final é escrito a partir delas.
4. Com a estratégia `translate`, o resumo final é escrito em inglês e traduzido para português europeu.

## Cache, limites e novas tentativas

O `llm.py` guarda cada resposta em `.cache/`, num ficheiro cujo nome é o SHA-256 do modelo, das mensagens, da temperatura e do máximo de tokens. Repetir o mesmo pedido não gasta quota nem tempo.

O limitador de ritmo (janela deslizante de 60 s) só atua se forem indicados limites, por exemplo `--rpm` e `--tpm` no `batch.py`. Os pedidos que falham são repetidos até 6 vezes com espera crescente (até 60 s), respeitando o `retry-after` nos erros 429. Os erros 4xx não se repetem.

Num fornecedor com quota, como a Groq no plano gratuito (cerca de 30 pedidos/min, 8000 tokens/min e 200 000 tokens/dia; confirmar em console.groq.com, página Limits), os artigos longos e as pastas demoram alguns minutos. Com o Ollama não há quota: a velocidade depende do hardware e o modelo processa um pedido de cada vez.

## Estrutura

| Ficheiro / pasta | Função |
| --- | --- |
| `app.py` | Servidor web (Flask): artigo único e pasta |
| `main.py` | Linha de comandos |
| `batch.py` | Processamento em lote; também fornece `summarize_file` ao `app.py` |
| `loader.py` | Leitura e limpeza do texto, corte das referências |
| `chunking.py` | Divisão do texto em blocos |
| `prompts.py` | Instruções enviadas ao modelo, construídas a partir das opções |
| `summarizer.py` | Processo de sumarização (direto, ou map-reduce para artigos longos) |
| `llm.py` | Cliente da API, com cache, limite de ritmo e novas tentativas |
| `analysis.py` | Comparação dos resumos por modelo |
| `templates/`, `static/` | Interface web (HTML, CSS, JavaScript) |
| `uploads/` | Ficheiros temporários da aplicação web |
| `outputs/` | Resumos gerados |
| `.cache/` | Respostas do modelo já obtidas |

## Limitações

- PDFs digitalizados, sem texto selecionável, não são suportados (não há OCR). No modo pasta, são marcados como falhados com essa indicação.
- Os limites do fornecedor, ou o hardware nos modelos locais, tornam lentos os artigos longos e as pastas grandes.
- O progresso dos trabalhos em pasta não sobrevive a um reinício do servidor.
- Os modelos pequenos podem não respeitar o tamanho pedido.
- Os resumos podem conter erros ou omissões: confirmar sempre no artigo original.