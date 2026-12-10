"""Resume todos os PDFs de uma pasta, um a um: python batch.py artigos"""

import argparse
import time
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).with_name(".env"))

from llm import LLMClient
from loader import load_text
from summarizer import Options, summarize


def main():
    ap = argparse.ArgumentParser(description="Resume uma pasta de PDFs")
    ap.add_argument("pasta")
    ap.add_argument("--out", default="outputs/batch")
    ap.add_argument("--length", choices=["short", "medium", "long"], default="short")
    ap.add_argument("--rpm", type=int, default=25, help="pedidos por minuto")
    ap.add_argument("--tpm", type=int, default=7000, help="tokens por minuto")
    ap.add_argument("--rondas", type=int, default=3, help="tentativas por ficheiro")
    ap.add_argument("--espera", type=int, default=120, help="segundos entre rondas")
    args = ap.parse_args()

    pasta = Path(args.pasta)
    if not pasta.is_dir():
        raise SystemExit(f"A pasta não existe: {pasta}")
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    opts = Options("topics", args.length, "technical", "pt", "direct")
    llm = LLMClient(max_rpm=args.rpm, max_tpm=args.tpm)

    def destino(pdf):
        return out / f"{pdf.stem}_{args.length}.md"

    pdfs = sorted(p for p in pasta.iterdir() if p.suffix.lower() == ".pdf")
    pendentes = [p for p in pdfs if not destino(p).exists()]
    print(f"{len(pdfs)} PDFs, {len(pendentes)} por resumir.")

    for ronda in range(1, args.rondas + 1):
        falhados = []
        for i, pdf in enumerate(pendentes, 1):
            print(f"[ronda {ronda}] {i}/{len(pendentes)} {pdf.name}", flush=True)
            try:
                texto = load_text(str(pdf))
                if not texto:
                    print("  sem texto (PDF digitalizado?), ignorado")
                    continue
                resumo = summarize(texto, llm, opts, chunk_chars=8000)
                if not resumo or not resumo.strip():
                    raise ValueError("resumo vazio")
                # grava num temporário para nunca deixar um resumo a meio
                tmp = destino(pdf).with_suffix(".tmp")
                tmp.write_text(resumo, encoding="utf-8")
                tmp.replace(destino(pdf))
                print(f"  guardado em {destino(pdf)}")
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