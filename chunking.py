"""Divisão de texto longo em pedaços que cabem no limite de tokens do modelo."""

import re


def _split_long(paragraph: str, max_chars: int) -> list[str]:
    """Parte um parágrafo gigante por frases (ou à força, em último caso)."""
    sentences = re.split(r"(?<=[.!?])\s+", paragraph)
    pieces, current = [], ""
    for s in sentences:
        while len(s) > max_chars:  # frase maior que o limite: corte à força
            if current:
                pieces.append(current)
                current = ""
            pieces.append(s[:max_chars])
            s = s[max_chars:]
        if current and len(current) + len(s) + 1 > max_chars:
            pieces.append(current)
            current = s
        else:
            current = f"{current} {s}".strip()
    if current:
        pieces.append(current)
    return pieces


def split_text(text: str, max_chars: int = 8000) -> list[str]:
    """Agrupa parágrafos até max_chars por pedaço (~2000 tokens com 8000 chars)."""
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    pieces = []
    for p in paragraphs:
        pieces.extend(_split_long(p, max_chars) if len(p) > max_chars else [p])

    chunks, current = [], ""
    for p in pieces:
        if current and len(current) + len(p) + 2 > max_chars:
            chunks.append(current)
            current = p
        else:
            current = f"{current}\n\n{p}".strip()
    if current:
        chunks.append(current)
    return chunks
