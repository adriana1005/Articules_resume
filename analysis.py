'''Analise a performance de cada modelo utilizado, para chegar á conclusão 
de qual é o melhor modelo para o projeto.'''

import csv
import json
import re
from pathlib import Path

from llm import LLMClient

INPUT_DIR = Path("outputs/benchmark")
REPORT_DIR = Path("outputs/analysis")
REPORT_DIR.mkdir(parents=True, exist_ok=True)

# Palavras/padrões comuns de inglês ou mistura de línguas para detetar sinais de não-tradução
EN_MARKERS = {
    "the", "and", "with", "from", "that", "this", "which", "using", "used",
    "results", "method", "methods", "study", "paper", "model", "models",
    "data", "based", "between", "however", "therefore", "conclusion",
}

PT_MARKERS = {
    "de", "que", "em", "para", "com", "os", "as", "uma", "um", "dos", "das",
    "por", "se", "ao", "aos", "na", "no", "nas", "nos", "como", "mais",
}


def parse_filename(stem: str) -> tuple[str, str]:
    """Espera algo como '<modelo>__<artigo>' ou '<artigo>__<modelo>'."""
    if "__" in stem:
        left, right = stem.split("__", 1)
        return left, right
    return "desconhecido", stem


def analyze_text_metrics(text: str) -> dict:
    words = re.findall(r"\b\w+\b", text.lower())
    word_count = len(words)
    unique_words = len(set(words))
    lexical_diversity = round(unique_words / word_count, 3) if word_count else 0.0

    sentences = [s.strip() for s in re.split(r"[.!?]+", text) if s.strip()]
    avg_sentence_len = round(word_count / len(sentences), 1) if sentences else 0.0

    bullet_lines = [
        line.strip()
        for line in text.splitlines()
        if re.match(r"^\s*([-*•]|\d+[.)])\s+", line)
    ]

    en_hits = sum(1 for w in words if w in EN_MARKERS)
    pt_hits = sum(1 for w in words if w in PT_MARKERS)
    en_ratio = round((en_hits / word_count) * 100, 2) if word_count else 0.0
    pt_ratio = round((pt_hits / word_count) * 100, 2) if word_count else 0.0

    # Deteta repetições consecutivas de linhas ou frases longas
    lines = [ln.strip().lower() for ln in text.splitlines() if len(ln.strip()) > 20]
    repeated_lines = len(lines) - len(set(lines))

    return {
        "chars": len(text),
        "words": word_count,
        "unique_words": unique_words,
        "lexical_diversity": lexical_diversity,
        "sentences": len(sentences),
        "avg_sentence_len": avg_sentence_len,
        "bullet_items": len(bullet_lines),
        "repeated_lines": repeated_lines,
        "pt_marker_pct": pt_ratio,
        "en_marker_pct": en_ratio,
    }


def llm_judge_summary(judge_llm: LLMClient, summary_text: str) -> dict:
    """Usa um modelo do Ollama como juiz para avaliar fidelidade científica e PT."""
    system = (
        "És um avaliador rigoroso de resumos de artigos científicos traduzidos/redigidos em português. "
        "Responde APENAS com um JSON válido com chaves inteiras de 1 a 5: "
        '{"pt_naturalness": 0, "technical_rigor": 0, "structure_clarity": 0, "notes": "..."}'
    )
    user = (
        "Avalia o resumo seguinte (1 = muito mau, 5 = excelente):\n"
        "- pt_naturalness: fluidez e correção em português\n"
        "- technical_rigor: rigor técnico e ausência de inglês residual injustificado\n"
        "- structure_clarity: organização e concisão\n"
        "- notes: justificação curta (máx. 25 palavras) em português\n\n"
        f"RESUMO:\n{summary_text[:6000]}"
    )
    raw = judge_llm.complete(system, user, temperature=0.1, max_tokens=400)
    match = re.search(r"\{.*\}", raw, re.DOTALL)
    if not match:
        return {"pt_naturalness": "", "technical_rigor": "", "structure_clarity": "", "notes": raw[:120]}
    try:
        data = json.loads(match.group(0))
        return {
            "pt_naturalness": data.get("pt_naturalness", ""),
            "technical_rigor": data.get("technical_rigor", ""),
            "structure_clarity": data.get("structure_clarity", ""),
            "notes": str(data.get("notes", "")).strip(),
        }
    except json.JSONDecodeError:
        return {"pt_naturalness": "", "technical_rigor": "", "structure_clarity": "", "notes": "JSON inválido"}


def main(use_llm_judge: bool = False, judge_model: str | None = None):
    files = sorted(INPUT_DIR.glob("*.txt"))
    if not files:
        print(f"Nenhum ficheiro .txt encontrado em {INPUT_DIR}")
        return

    judge_llm = LLMClient(model=judge_model, cache_dir=".cache_judge") if use_llm_judge else None

    # Se existir resultados.csv do benchmark anterior, carrega tempos/orig_words
    bench_meta = {}
    bench_csv = INPUT_DIR / "resultados.csv"
    if bench_csv.exists():
        with bench_csv.open("r", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                key = Path(row.get("output_txt", "")).stem
                bench_meta[key] = row

    rows = []
    for path in files:
        content = path.read_text(encoding="utf-8").strip()
        model_name, article_name = parse_filename(path.stem)
        metrics = analyze_text_metrics(content)

        meta = bench_meta.get(path.stem, {})
        orig_words = int(meta["orig_words"]) if meta.get("orig_words", "").isdigit() else None
        compression_pct = (
            round((1 - metrics["words"] / orig_words) * 100, 2)
            if orig_words and orig_words > 0
            else ""
        )

        row = {
            "file": path.name,
            "model": meta.get("model") or model_name,
            "article": meta.get("file") or article_name,
            "time_s": meta.get("time_s", ""),
            "orig_words": orig_words or "",
            "summary_words": metrics["words"],
            "compression_pct": compression_pct,
            "bullet_items": metrics["bullet_items"],
            "repeated_lines": metrics["repeated_lines"],
            "pt_marker_pct": metrics["pt_marker_pct"],
            "en_marker_pct": metrics["en_marker_pct"],
            "lexical_diversity": metrics["lexical_diversity"],
        }

        if judge_llm and content:
            scores = llm_judge_summary(judge_llm, content)
            row.update(scores)

        rows.append(row)

    csv_out = REPORT_DIR / "analise_resumos.csv"
    with csv_out.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    md_out = REPORT_DIR / "relatorio_comparativo.md"
    headers = list(rows[0].keys())
    md_lines = [
        "# Análise Comparativa dos Resumos por Modelo\n",
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(["---"] * len(headers)) + " |",
    ]
    for r in rows:
        md_lines.append("| " + " | ".join(str(r[h]) for h in headers) + " |")
    md_out.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    print(f"Análise concluída para {len(rows)} resumo(s).")
    print(f"- CSV: {csv_out}")
    print(f"- Markdown: {md_out}")


if __name__ == "__main__":
    # Muda use_llm_judge=True se quiseres também pontuação automática por um modelo do Ollama
    main(use_llm_judge=False, judge_model=None)