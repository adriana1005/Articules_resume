"""Mesma coisa que o app.py, mas em linha de comandos para poder testar rapidamente: python main.py artigo.pdf --compression medium --model qwen2.5:7b

como correr: python main.py artigo.pdf --compression medium --model qwen2.5:7b
"""

import argparse
import time
import uuid
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).with_name(".env"))

from llm import LLMClient
from loader import load_text
from summarizer import Options, summarize

BASE_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = BASE_DIR / "outputs"
UPLOAD_DIR = BASE_DIR / "uploads"

OUTPUT_DIR.mkdir(exist_ok=True)
UPLOAD_DIR.mkdir(exist_ok=True)

ALLOWED_EXTENSIONS = {"pdf", "txt"}
MAX_FILE_SIZE = 30 * 1024 * 1024
COMPRESSION_TO_LENGTH = {
    "low": "long",
    "medium": "medium",
    "high": "short",
}


def validate_file(file_path: Path) -> None:
    if not file_path.is_file():
        raise FileNotFoundError(f"Ficheiro não encontrado: {file_path}")

    ext = file_path.suffix.lstrip(".").lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise ValueError("Formato não suportado. Utiliza PDF ou TXT.")

    size = file_path.stat().st_size
    if size == 0:
        raise ValueError("O ficheiro está vazio.")
    if size > MAX_FILE_SIZE:
        raise ValueError("O ficheiro excede o limite de 30 MB.")


def parse_args():
    ap = argparse.ArgumentParser(
        description="Sumarização e tradução técnica de artigos científicos (CLI)"
    )
    ap.add_argument("ficheiro", help="Caminho para o PDF ou TXT do artigo")
    ap.add_argument(
        "--compression",
        choices=["low", "medium", "high"],
        default="medium",
        help="Nível de compressão: low (long), medium (medium), high (short)",
    )
    ap.add_argument(
        "--chunk-chars",
        type=int,
        default=8000,
        help="Tamanho aproximado de cada bloco em caracteres (por defeito: 8000)",
    )
    ap.add_argument(
        "--model",
        default=None,
        help="Sobrescreve o modelo definido em LLM_MODEL no .env",
    )
    return ap.parse_args()


def main():
    args = parse_args()
    source_path = Path(args.ficheiro)
    validate_file(source_path)

    document_id = str(uuid.uuid4())
    temp_input = UPLOAD_DIR / f"{document_id}_{source_path.name}"
    output_path = OUTPUT_DIR / f"{document_id}.txt"

    llm = LLMClient(model=args.model)
    length = COMPRESSION_TO_LENGTH[args.compression]
    opts = Options(
        format="topics",
        length=length,
        level="technical",
        lang="pt",
        strategy="translate",
    )

    try:
        temp_input.write_bytes(source_path.read_bytes())
        start_time = time.time()

        text = load_text(str(temp_input))
        if not text or not text.strip():
            raise ValueError("Não foi possível extrair texto do documento.")

        original_words = len(text.split())
        summary = summarize(text, llm, opts, chunk_chars=args.chunk_chars)

        if not summary or not str(summary).strip():
            raise ValueError("O modelo não devolveu um resumo válido.")

        summary = str(summary).strip()
        summary_words = len(summary.split())
        elapsed_time = round(time.time() - start_time, 2)
        compression_rate = (
            round((1 - summary_words / original_words) * 100, 2)
            if original_words
            else 0.0
        )

        output_path.write_text(summary, encoding="utf-8")

        print("\n" + summary + "\n")
        print(f"Document ID:    {document_id}")
        print(f"Guardado em:    {output_path}")
        print(f"Palavras orig.: {original_words}")
        print(f"Palavras res.:  {summary_words}")
        print(f"Compressão:     {compression_rate}%")
        print(f"Tempo:          {elapsed_time}s")
        print(
            f"LLM stats:      calls={llm.stats['calls']} | "
            f"cache_hits={llm.stats['cache_hits']} | "
            f"retries={llm.stats['retries']}"
        )
    finally:
        if temp_input.exists():
            temp_input.unlink()


if __name__ == "__main__":
    main()