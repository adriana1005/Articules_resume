"""Construção dos prompts a partir das opções do utilizador."""

FORMAT_GUIDE = {
    "topics": "a bullet-point list (one key idea per bullet, no long sentences)",
    "paragraph": "continuous prose in flowing paragraphs, with no bullet points",
    "sections": (
        "short labeled sections, using only those that the text supports: "
        "Objective, Method, Results, Conclusions, Limitations"
    ),
}

LENGTH_GUIDE = {
    "topics": {"short": "4 to 5 bullets", "medium": "8 to 10 bullets", "long": "12 to 15 bullets"},
    "paragraph": {"short": "about 100 words", "medium": "about 250 words", "long": "about 500 words"},
    "sections": {"short": "about 150 words in total", "medium": "about 300 words in total", "long": "about 600 words in total"},
}

LEVEL_GUIDE = {
    "technical": "Keep the technical terminology of the paper. Write for a reader from the same field.",
    "simple": (
        "Write in plain language for a non-expert. Use short sentences, avoid jargon "
        "and briefly explain any technical term you must keep."
    ),
}

LANG_GUIDE = {
    "en": "English",
    "pt": "European Portuguese (pt-PT, not Brazilian Portuguese)",
}

MAP_SYSTEM = (
    "You extract faithful notes from one part of a scientific paper. "
    "Use ONLY information present in the text. Never invent or infer facts. "
    "Keep numbers, names, datasets, methods and results exact. "
    "Output concise bullet-point notes in English and nothing else."
)

MERGE_SYSTEM = (
    "You merge bullet-point notes taken from different parts of the same scientific paper "
    "into a single, shorter set of notes. Remove duplicates, keep numbers and names exact, "
    "and never add information that is not in the notes. Output bullet points in English only."
)

TRANSLATE_SYSTEM = (
    "You translate text into European Portuguese (pt-PT, not Brazilian Portuguese). "
    "Preserve the structure and formatting (bullets, headings, paragraphs) and keep numbers, "
    "names and citations unchanged. Output only the translation."
)


def final_system(fmt: str, length: str, level: str, lang: str) -> str:
    return (
        "You summarize scientific papers faithfully. "
        "Use ONLY information contained in the provided text; if something is not stated, "
        "do not say it. Do not add opinions or outside knowledge.\n"
        f"Format: {FORMAT_GUIDE[fmt]}.\n"
        f"Length: {LENGTH_GUIDE[fmt][length]}.\n"
        f"Reading level: {LEVEL_GUIDE[level]}\n"
        f"Output language: {LANG_GUIDE[lang]}.\n"
        "Output only the summary, with no preamble."
    )


def map_user(chunk: str, index: int, total: int) -> str:
    return f"Part {index} of {total} of the paper:\n\n{chunk}"


def final_user(content: str, from_notes: bool) -> str:
    label = "Notes extracted from the whole paper" if from_notes else "Paper text"
    return f"{label}:\n\n{content}"
