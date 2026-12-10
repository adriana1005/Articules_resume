'''
Interface web (GET /): devolve o template index.html, onde o utilizador 
escolhe o ficheiro e as opções de sumarização.


Upload e validação (POST /api/summarize): verifica se há ficheiro, se a extensão é pdf ou txt
 e se o tamanho não passa de 30 MB. Gera um document_id único (uuid4) para isolar o ficheiro temporário e o resumo final.

Extração e limpeza (load_text): lê o texto do documento guardado em uploads/ 
e conta o número de palavras originais.

Sumarização e tradução (Options + summarize): configura os parâmetros e executa a sumarização em português com estilo técnico, 
dividindo o texto em blocos de cerca de 8000 caracteres (chunk_chars=8000).

Persistência e resposta: guarda o resumo em outputs/<document_id>.txt, apaga sempre o ficheiro original no bloco finally e devolve 
o resumo junto com métricas (palavras, taxa de compressão e tempo decorrido).

Download (GET /api/download/<document_id>): envia o ficheiro .txt gerado 
com o nome resumo_cientifico.txt

'''
import os
import time
import uuid
from pathlib import Path

from flask import (
    Flask, render_template, request,
    jsonify, send_file
)
from werkzeug.utils import secure_filename

from loader import load_text
from llm import LLMClient
from summarizer import Options, summarize



BASE_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = BASE_DIR / "outputs"
UPLOAD_DIR = BASE_DIR / "uploads"

OUTPUT_DIR.mkdir(exist_ok=True)
UPLOAD_DIR.mkdir(exist_ok=True)

ALLOWED_EXTENSIONS = {"pdf", "txt"}
MAX_FILE_SIZE = 30 * 1024 * 1024

app = Flask(__name__)

llm = LLMClient()

app.config["MAX_CONTENT_LENGTH"] = MAX_FILE_SIZE


def allowed_file(filename):
    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS
    )


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/summarize", methods=["POST"])
def summarize_route():

    if "file" not in request.files:
        return jsonify({"error": "Nenhum ficheiro enviado."}), 400

    file = request.files["file"]

    if not file.filename:
        return jsonify({"error": "Seleciona um ficheiro."}), 400

    if not allowed_file(file.filename):
        return jsonify({"error": "Formato não suportado. Utiliza PDF ou TXT."}), 400

    filename = secure_filename(file.filename)

    compression = request.form.get("compression", "medium")
    method = request.form.get("method", "auto")

    if compression not in {"low", "medium", "high"}:
        return jsonify({"error": "Nível de compressão inválido."}), 400

    if method not in {"auto", "direct", "map_reduce"}:
        return jsonify({"error": "Método inválido."}), 400

    document_id = str(uuid.uuid4())

    input_path = UPLOAD_DIR / f"{document_id}_{filename}"

    output_path = OUTPUT_DIR / f"{document_id}.txt"

    try:
        file.save(input_path)

        start_time = time.time()

        # 1. Extrair e limpar o texto
        text = load_text(str(input_path))

        if not text or not text.strip():
            return jsonify({"error": "Não foi possível extrair texto do documento."}), 400

        original_words = len(text.split())

        # 2. Executar o pipeline de sumarização
        # 2. Executar o pipeline de sumarização
        length = {"low": "long", "medium": "medium", "high": "short"}[compression]
        opts = Options(format="topics", length=length, level="technical", lang="pt", strategy="translate")
        summary = summarize(text, llm, opts, chunk_chars=8000)

        if not summary or not str(summary).strip():
            raise ValueError("O modelo não devolveu um resumo válido.")

        summary = str(summary).strip()

        summary_words = len(summary.split())

        elapsed_time = round(time.time() - start_time, 2)

        compression_rate = round(
            (1 - summary_words / original_words) * 100, 2
        ) if original_words else 0

        # 3. Guardar o resumo
        output_path.write_text(summary, encoding="utf-8")

        return jsonify({
            "success": True,
            "document_id": document_id,
            "filename": filename,
            "summary": summary,
            "original_words": original_words,
            "summary_words": summary_words,
            "compression_rate": compression_rate,
            "processing_time": elapsed_time
        })

    except Exception as e:
        app.logger.exception("Erro durante a sumarização")
        return jsonify({"error": str(e)}), 500

    finally:
        if input_path.exists():
            input_path.unlink()


@app.route("/api/download/<document_id>")
def download(document_id):

    if not document_id.isalnum() and "-" in document_id:
        pass
    elif not document_id.isalnum():
        return jsonify({"error": "Identificador inválido."}), 400

    path = OUTPUT_DIR / f"{document_id}.txt"

    if not path.is_file():
        return jsonify({"error": "Resumo não encontrado."}), 404

    return send_file(
        path,
        as_attachment=True,
        download_name="resumo_cientifico.txt"
    )


@app.errorhandler(413)
def file_too_large(error):
    return jsonify({
        "error": "O ficheiro excede o limite de 30 MB."
    }), 413


if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=5000,
        debug=False
    )
