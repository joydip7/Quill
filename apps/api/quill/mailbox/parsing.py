import base64
import re

from bs4 import BeautifulSoup

FOOTER_MARKERS = [
    "unsubscribe",
    "do not reply",
    "terms and conditions",
    "privacy policy",
    "all rights reserved",
    "copyright",
]


def html_to_text(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "meta", "noscript", "head"]):
        tag.decompose()
    return soup.get_text(separator=" ")


def clean_text(text: str) -> str:
    """Drop links, extra spaces and the legal footer."""
    text = re.sub(r"https?://\S+", "", text)
    text = re.sub(r"\s+", " ", text).strip()

    # Only cut in the second half: many newsletters put "unsubscribe" at the top.
    lowered = text.lower()
    cuts = [lowered.find(marker, len(text) // 2) for marker in FOOTER_MARKERS]
    cuts = [cut for cut in cuts if cut != -1]
    return text[: min(cuts)].strip() if cuts else text


def _find_part(payload: dict, mime_type: str) -> str:
    data = payload.get("body", {}).get("data")
    if payload.get("mimeType") == mime_type and data:
        return base64.urlsafe_b64decode(data).decode("utf-8", errors="ignore")
    for part in payload.get("parts", []):
        found = _find_part(part, mime_type)
        if found:
            return found
    return ""


def extract_body(payload: dict) -> str:
    """Readable text of a Gmail message, preferring the plain text version."""
    plain = _find_part(payload, "text/plain")
    if plain.strip():
        return clean_text(plain)
    return clean_text(html_to_text(_find_part(payload, "text/html")))


def has_part(payload: dict, mime_type: str) -> bool:
    return payload.get("mimeType") == mime_type or any(
        has_part(part, mime_type) for part in payload.get("parts", [])
    )


def extract_links(payload: dict) -> tuple[str, ...]:
    """Web addresses in the email, before cleaning removes them. At most 50."""
    text = _find_part(payload, "text/plain") + " " + _find_part(payload, "text/html")
    return tuple(dict.fromkeys(re.findall(r"https?://[^\s\"'<>)]+", text)))[:50]
