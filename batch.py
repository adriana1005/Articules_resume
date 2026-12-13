"""Resume todos os PDFs/TXTs de uma pasta, um a um: python batch.py artigos

Este módulo também é usado pelo app.py (summarize_file e NoTextError).
"""

import argparse
import time
from pathlib import Path

from dotenv import load_dotenv

# carregado logo no import, para o app.py também ler o .env (ex.: modelo do Ollama)
load_dotenv(Path(__file__).with_name(".env"))

from llm import LLMClient
from loader import load_text
from summarizer import Options, summarize


class NoTextError(Exception):
    """Documento sem texto extraível (ex.: PDF digitalizado)."""


def summarize_file(path, llm, opts, chunk_chars=8000):
    """Lê um ficheiro e devolve (palavras_originais, resumo)."""
    texto = load_text(str(path))
    if not texto or not texto.strip():
        raise NoTextError("Sem texto extraível (PDF digitalizado?).")
    resumo = summarize(texto, llm, opts, chunk_chars=chunk_chars)
    if not resumo or not str(resumo).strip():
        raise ValueError("O modelo não devolveu um resumo válido.")
    return len(texto.split()), str(resumo).strip()


def main():
    ap = argparse.ArgumentParser(description="Resume uma pasta de PDFs")
    ap.add_argument("pasta")
    ap.add_argument("--out", default="outputs/batch")
    ap.add_argument("--length", choices=["short", "medium", "long"], default="short")
    ap.add_argument("--rpm", type=int, default=None,
                    help="limite de pedidos por minuto (opcional; desnecessário com Ollama)")
    ap.add_argument("--tpm", type=int, default=None,
                    help="limite de tokens por minuto (opcional; desnecessário com Ollama)")
    ap.add_argument("--rondas", type=int, default=3, help="tentativas por ficheiro")
    ap.add_argument("--espera", type=int, default=120, help="segundos entre rondas")
    args = ap.parse_args()

    pasta = Path(args.pasta)
    if not pasta.is_dir():
        raise SystemExit(f"A pasta não existe: {pasta}")
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    opts = Options(format="topics", length=args.length, level="technical",
                   lang="pt", strategy="direct")
    limites = {}
    if args.rpm:
        limites["max_rpm"] = args.rpm
    if args.tpm:
        limites["max_tpm"] = args.tpm
    llm = LLMClient(**limites)

    def destino(pdf):
        return out / f"{pdf.stem}_{args.length}.md"

    pdfs = sorted(p for p in pasta.iterdir()
                  if p.suffix.lower() in {".pdf", ".txt"})
    pendentes = [p for p in pdfs if not destino(p).exists()]
    print(f"{len(pdfs)} ficheiros, {len(pendentes)} por resumir.")

    for ronda in range(1, args.rondas + 1):
        falhados = []
        for i, pdf in enumerate(pendentes, 1):
            print(f"[ronda {ronda}] {i}/{len(pendentes)} {pdf.name}", flush=True)
            try:
                _, resumo = summarize_file(pdf, llm, opts)
                # grava num temporário para nunca deixar um resumo a meio
                tmp = destino(pdf).with_suffix(".tmp")
                tmp.write_text(resumo, encoding="utf-8")
                tmp.replace(destino(pdf))
                print(f"  guardado em {destino(pdf)}")
            except NoTextError as e:
                print(f"  ignorado: {e}")
            except Exception as e:
                print(f"  falhou: {e}")
                falhados.append(pdf)
        pendentes = falhados
        if not pendentes:
            break
        if ronda < args.rondas:
            print(f"{len(pendentes)} falharam. Nova tentativa daqui a {args.espera}s.")
            time.sleep(args.espera)

    if pendentes:
        print("Por resumir:", ", ".join(p.name for p in pendentes))
        print("Corre o mesmo comando mais tarde para continuar.")


if __name__ == "__main__":
    main()