'''
Interface web (GET /): devolve o template index.html, onde o utilizador
escolhe entre um artigo único ou uma pasta de artigos.

Artigo único (POST /api/summarize): valida o ficheiro (pdf/txt, até 30 MB),
resume em português com estilo técnico e devolve o resumo com métricas.
Download em GET /api/download/<document_id>.

Pasta (POST /api/batch): recebe vários ficheiros, cria um trabalho que corre
em segundo plano (um ficheiro de cada vez) e devolve um job_id.
  GET /api/batch/<job_id>                 -> progresso ficheiro a ficheiro
  GET /api/batch/<job_id>/item/<id>       -> texto do resumo de um ficheiro
  GET /api/batch/<job_id>/download        -> ZIP com todos os resumos
'''
import io
import os
import shutil
import threading
import time
import uuid
import zipfile
from pathlib import Path

from flask import (
    Flask, render_template, request,
    jsonify, send_file
)
from werkzeug.utils import secure_filename

# batch importa-se primeiro: carrega o .env antes de criar os clientes LLM
from batch import NoTextError, summarize_file
from llm import LLMClient
from summarizer import Options


BASE_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = BASE_DIR / "outputs"
UPLOAD_DIR = BASE_DIR / "uploads"
BATCH_DIR = OUTPUT_DIR / "batch"

OUTPUT_DIR.mkdir(exist_ok=True)
UPLOAD_DIR.mkdir(exist_ok=True)
BATCH_DIR.mkdir(exist_ok=True)

ALLOWED_EXTENSIONS = {"pdf", "txt"}
MAX_FILE_SIZE = 30 * 1024 * 1024          # por ficheiro
MAX_REQUEST_SIZE = 500 * 1024 * 1024      # pedido inteiro (pasta)

MAX_ATTEMPTS = 3      # tentativas por ficheiro no modo pasta
RETRY_WAIT = 10       # segundos entre tentativas

# "direct" faz menos chamadas ao modelo que "translate": melhor para pastas
BATCH_STRATEGY = "direct"

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = MAX_REQUEST_SIZE
app.config["MAX_FORM_PARTS"] = 5000       # pastas com muitos ficheiros

llm = LLMClient()

JOBS = {}
RUN_LOCK = threading.Lock()   # um lote de cada vez (o Ollama local é o gargalo)


# ---------------------------------------------------------------- utilitários

def allowed_file(filename):
    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS
    )


def valid_uuid(value):
    try:
        uuid.UUID(value)
        return True
    except (ValueError, AttributeError):
        return False


def file_size(file):
    file.seek(0, os.SEEK_END)
    size = file.tell()
    file.seek(0)
    return size


VALID_OPTIONS = {
    "format": {"topics", "paragraph", "sections"},
    "length": {"short", "medium", "long"},
    "level": {"technical", "simple"},
    "lang": {"pt", "en"},
    "strategy": {"direct", "translate"},
}

# compatibilidade com o campo antigo "compression" do formulário
LEGACY_LENGTH = {"low": "long", "medium": "medium", "high": "short"}


def parse_options(form, default_strategy):
    """Lê as opções do formulário e valida-as. Levanta ValueError se inválidas."""
    values = {
        "format": form.get("format", "topics"),
        "length": form.get("length")
                  or LEGACY_LENGTH.get(form.get("compression", ""), "medium"),
        "level": form.get("level", "technical"),
        "lang": form.get("lang", "pt"),
        "strategy": form.get("strategy", default_strategy),
    }
    for key, value in values.items():
        if value not in VALID_OPTIONS[key]:
            raise ValueError(f"Opção inválida: {key} = {value!r}.")
    return Options(**values)


# ------------------------------------------------------------------- páginas

@app.route("/")
def index():
    return render_template("index.html")


# ------------------------------------------------------------- artigo único

@app.route("/api/summarize", methods=["POST"])
def summarize_route():

    if "file" not in request.files:
        return jsonify({"error": "Nenhum ficheiro enviado."}), 400

    file = request.files["file"]

    if not file.filename:
        return jsonify({"error": "Seleciona um ficheiro."}), 400

    if not allowed_file(file.filename):
        return jsonify({"error": "Formato não suportado. Utiliza PDF ou TXT."}), 400

    if file_size(file) > MAX_FILE_SIZE:
        return jsonify({"error": "O ficheiro excede o limite de 30 MB."}), 413

    filename = secure_filename(file.filename)

    method = request.form.get("method", "auto")

    if method not in {"auto", "direct", "map_reduce"}:
        return jsonify({"error": "Método inválido."}), 400

    try:
        opts = parse_options(request.form, default_strategy="translate")
    except ValueError as e:
        return jsonify({"error": str(e)}), 400

    document_id = str(uuid.uuid4())
    input_path = UPLOAD_DIR / f"{document_id}_{filename}"
    output_path = OUTPUT_DIR / f"{document_id}.txt"

    try:
        file.save(input_path)

        start_time = time.time()

        original_words, summary = summarize_file(input_path, llm, opts)

        summary_words = len(summary.split())
        elapsed_time = round(time.time() - start_time, 2)

        compression_rate = round(
            (1 - summary_words / original_words) * 100, 2
        ) if original_words else 0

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

    except NoTextError:
        return jsonify({"error": "Não foi possível extrair texto do documento."}), 400

    except Exception as e:
        app.logger.exception("Erro durante a sumarização")
        return jsonify({"error": str(e)}), 500

    finally:
        if input_path.exists():
            input_path.unlink()


@app.route("/api/download/<document_id>")
def download(document_id):

    if not valid_uuid(document_id):
        return jsonify({"error": "Identificador inválido."}), 400

    path = OUTPUT_DIR / f"{document_id}.txt"

    if not path.is_file():
        return jsonify({"error": "Resumo não encontrado."}), 404

    return send_file(
        path,
        as_attachment=True,
        download_name="resumo_cientifico.txt"
    )


# -------------------------------------------------------------------- pasta

def run_batch(job_id, opts):
    """Corre numa thread: resume os ficheiros do trabalho, um a um."""
    job = JOBS[job_id]
    with RUN_LOCK:
        job["status"] = "running"
        for item in job["items"]:
            if item["status"] != "pending":
                continue
            item["status"] = "running"
            for attempt in range(1, MAX_ATTEMPTS + 1):
                try:
                    start = time.time()
                    original, summary = summarize_file(
                        item["_in"], llm, opts)
                    item["_out"].write_text(summary, encoding="utf-8")
                    item.update(
                        status="done", error=None,
                        original_words=original,
                        summary_words=len(summary.split()),
                        seconds=round(time.time() - start, 2),
                    )
                    break
                except NoTextError as e:        # não adianta repetir
                    item.update(status="failed", error=str(e))
                    break
                except Exception as e:
                    item["error"] = str(e)
                    if attempt == MAX_ATTEMPTS:
                        item["status"] = "failed"
                    else:
                        time.sleep(RETRY_WAIT)
            item["_in"].unlink(missing_ok=True)
        job["status"] = "done"
        shutil.rmtree(job["_upload_dir"], ignore_errors=True)


@app.route("/api/batch", methods=["POST"])
def batch_start():
    files = [f for f in request.files.getlist("files") if f.filename]
    if not files:
        return jsonify({"error": "Nenhum ficheiro enviado."}), 400

    try:
        opts = parse_options(request.form, default_strategy=BATCH_STRATEGY)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400

    job_id = str(uuid.uuid4())
    upload_dir = UPLOAD_DIR / job_id
    out_dir = BATCH_DIR / job_id
    upload_dir.mkdir()
    out_dir.mkdir()

    items, used = [], set()
    for i, f in enumerate(files):
        # com webkitdirectory o nome vem como "pasta/sub/ficheiro.pdf"
        name = secure_filename(Path(f.filename).name)
        item = {"id": i, "name": name or f.filename,
                "status": "pending", "error": None}

        if not name or not allowed_file(name):
            item.update(status="ignored", error="Formato não suportado.")
        elif file_size(f) > MAX_FILE_SIZE:
            item.update(status="ignored", error="Excede 30 MB.")
        else:
            out_name = f"{Path(name).stem}_resumo.txt"
            if out_name in used:                 # nomes repetidos em subpastas
                out_name = f"{Path(name).stem}_{i}_resumo.txt"
            used.add(out_name)
            item["_in"] = upload_dir / f"{i}_{name}"
            item["_out"] = out_dir / out_name
            f.save(item["_in"])
        items.append(item)

    JOBS[job_id] = {"status": "queued", "items": items,
                    "_upload_dir": upload_dir, "_out_dir": out_dir}

    threading.Thread(target=run_batch, args=(job_id, opts),
                     daemon=True).start()

    return jsonify({"success": True, "job_id": job_id, "total": len(items)})


@app.route("/api/batch/<job_id>")
def batch_status(job_id):
    job = JOBS.get(job_id) if valid_uuid(job_id) else None
    if not job:
        return jsonify({"error": "Trabalho não encontrado."}), 404

    items = [{k: v for k, v in it.items() if not k.startswith("_")}
             for it in job["items"]]
    finished = sum(it["status"] in {"done", "failed", "ignored"}
                   for it in items)
    return jsonify({"status": job["status"], "finished": finished,
                    "total": len(items), "items": items})


@app.route("/api/batch/<job_id>/item/<int:item_id>")
def batch_item(job_id, item_id):
    job = JOBS.get(job_id) if valid_uuid(job_id) else None
    if not job or item_id >= len(job["items"]):
        return jsonify({"error": "Não encontrado."}), 404

    item = job["items"][item_id]
    if item["status"] != "done":
        return jsonify({"error": "Resumo ainda não disponível."}), 404

    return jsonify({"summary": item["_out"].read_text(encoding="utf-8")})


@app.route("/api/batch/<job_id>/download")
def batch_download(job_id):
    job = JOBS.get(job_id) if valid_uuid(job_id) else None
    if not job:
        return jsonify({"error": "Trabalho não encontrado."}), 404

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for it in job["items"]:
            if it["status"] == "done":
                z.write(it["_out"], arcname=it["_out"].name)
    buf.seek(0)

    return send_file(buf, as_attachment=True, download_name="resumos.zip",
                     mimetype="application/zip")


# ------------------------------------------------------------------- erros

@app.errorhandler(413)
def file_too_large(error):
    return jsonify({
        "error": "O pedido excede o tamanho máximo permitido."
    }), 413


if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=5000,
        debug=False
    )