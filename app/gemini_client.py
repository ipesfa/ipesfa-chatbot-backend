import re

from google import genai
from google.genai import errors as genai_errors

from .config import Config


class QuotaExceededError(Exception):
    pass


_client: genai.Client | None = None


def _get_client() -> genai.Client:
    global _client
    if _client is None:
        _client = genai.Client(api_key=Config.GEMINI_API_KEY)
    return _client


def call_gemini(prompt: str) -> str:
    if Config.FORCE_GEMINI_FAILURE:
        raise QuotaExceededError("FORCE_GEMINI_FAILURE activo")

    try:
        response = _get_client().models.generate_content(
            model=Config.GEMINI_MODEL,
            contents=prompt,
        )
    except genai_errors.ClientError as e:
        code = getattr(e, "code", None)
        if code == 429 or "RESOURCE_EXHAUSTED" in str(e):
            raise QuotaExceededError(str(e)) from e
        raise

    text = strip_markdown((response.text or "").strip())
    if not text:
        raise QuotaExceededError("Respuesta vacía de Gemini")
    return text


def strip_markdown(text: str) -> str:
    """El widget muestra texto plano (textContent), así que el Markdown que
    Gemini a veces agrega aunque el prompt le pida que no lo haga se veía
    literal: "**ya pasó**". Lo sacamos acá, conservando el contenido."""
    # [texto](url) -> "texto (url)", o solo la url si el texto es la url.
    text = re.sub(
        r"\[([^\]]+)\]\((\S+?)\)",
        lambda m: m.group(2) if m.group(1).strip() == m.group(2) else f"{m.group(1)} ({m.group(2)})",
        text,
    )
    # Viñetas "* " / "- " / "+ " al principio de línea -> "• ".
    text = re.sub(r"(?m)^[ \t]*[*+-][ \t]+", "• ", text)
    # Títulos "# ...".
    text = re.sub(r"(?m)^[ \t]*#{1,6}[ \t]+", "", text)
    # Negrita/cursiva: **x**, __x__, *x*, _x_ (este último solo entre
    # no-letras, para no tocar direcciones como ciclo_introductorio).
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text, flags=re.S)
    text = re.sub(r"__(.+?)__", r"\1", text, flags=re.S)
    text = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"\1", text)
    text = re.sub(r"(?<!\w)_(?!\s)(.+?)(?<!\s)_(?!\w)", r"\1", text)
    # `código`
    text = re.sub(r"`([^`]+)`", r"\1", text)
    return text.strip()
