"""Pipeline de sumarização: texto curto direto, texto longo em map-reduce.
O que podes configurar (Options)
Formato: em tópicos, num parágrafo ou dividido por secções.

Tamanho: curto, médio ou longo.

Nível: técnico (mais rigoroso/especializado) ou simples (mais acessível).

Língua: português (pt) ou inglês (en).

Estratégia: direto na língua escolhida ou resumir em inglês e traduzir no fim.


"""

from dataclasses import dataclass

from chunking import split_text
from prompts import (
    MAP_SYSTEM,
    MERGE_SYSTEM,
    TRANSLATE_SYSTEM,
    final_system,
    final_user,
    map_user,
)


@dataclass
class Options:
    format: str = "topics"      # topics | paragraph | sections
    length: str = "medium"      # short | medium | long
    level: str = "technical"    # technical | simple
    lang: str = "pt"            # pt | en
    strategy: str = "direct"    # direct | translate (resumir em inglês e traduzir)


def summarize(text: str, llm, opts: Options, chunk_chars: int = 8000, log=print) -> str:
    chunks = split_text(text, chunk_chars)
    log(f"Texto dividido em {len(chunks)} pedaço(s).")

    # Estratégia "translate": resume em inglês e só no fim traduz para português.
    translate_after = opts.lang == "pt" and opts.strategy == "translate"
    out_lang = "en" if translate_after else opts.lang
    system = final_system(opts.format, opts.length, opts.level, out_lang)

    if len(chunks) == 1:
        summary = llm.complete(system, final_user(chunks[0], from_notes=False), max_tokens=2000)
    else:
        # MAP: notas fiéis de cada pedaço
        notes = []
        for i, chunk in enumerate(chunks, 1):
            log(f"  [map] pedaço {i}/{len(chunks)}")
            notes.append(llm.complete(MAP_SYSTEM, map_user(chunk, i, len(chunks)), max_tokens=900))

        # REDUCE intermédio: se as notas ainda forem grandes, fundir (máx. 3 rondas)
        for round_no in range(3):
            joined = "\n\n".join(notes)
            if len(joined) <= chunk_chars:
                break
            groups = split_text(joined, chunk_chars)
            log(f"  [reduce] ronda {round_no + 1}: {len(groups)} grupo(s)")
            notes = [llm.complete(MERGE_SYSTEM, g, max_tokens=900) for g in groups]
        joined = "\n\n".join(notes)

        log("  [final] a escrever o resumo")
        summary = llm.complete(system, final_user(joined, from_notes=True), max_tokens=2000)

    if translate_after:
        log("  [tradução] EN -> PT-PT")
        summary = llm.complete(TRANSLATE_SYSTEM, summary, max_tokens=2000)
    return summary
