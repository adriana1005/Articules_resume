"""Leitura de PDFs/TXT e limpeza básica do texto."""

import re
from pathlib import Path

_REF_HEADING = re.compile(
    r"^\s*(references|bibliography|referências|referencias)\s*$",
    re.IGNORECASE | re.MULTILINE,
)


def strip_references(text: str) -> str:
    """Corta a secção de referências (poupa tokens), se estiver no fim do artigo."""
    matches = list(_REF_HEADING.finditer(text))
    if matches and matches[-1].start() > len(text) * 0.6:
        return text[: matches[-1].start()]
    return text


def clean_text(text: str) -> str:
    text = strip_references(text)
    text = re.sub(r"-\n(\w)", r"\1", text)  # junta palavras hifenizadas no fim da linha
    text = re.sub(r"(?<!\n)\n(?!\n)", " ", text)  # junta linhas do mesmo parágrafo
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def load_text(path: str) -> str:
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(path)
    if p.suffix.lower() == ".pdf":
        import fitz  # PyMuPDF

        with fitz.open(p) as doc:
            raw = "\n\n".join(page.get_text() for page in doc)
    else:
        raw = p.read_text(encoding="utf-8", errors="ignore")
    return clean_text(raw)
