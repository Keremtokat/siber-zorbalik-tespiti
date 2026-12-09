"""Türkçe metin ön işleme.

Kurallar:
- Türkçe I/İ dönüşümüne uygun küçük harfe çevirme
- URL ve kullanıcı adlarını sabit belirteçlere dönüştürme
- Noktalama temizliği; "değil", "yok" gibi olumsuzluk ifadeleri korunur
- Fazla boşlukların giderilmesi
"""

import re

_URL_RE = re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE)
_MENTION_RE = re.compile(r"@\w+")
_HASHTAG_RE = re.compile(r"#(\w+)")
_PUNCT_RE = re.compile(r"[^\w\s@]", re.UNICODE)
_SPACE_RE = re.compile(r"\s+")

# TfidfVectorizer için: @user belirtecini ve tek karakterli sözcükleri korur.
TOKEN_PATTERN = r"(?u)@user|\b\w+\b"


def turkish_lower(text: str) -> str:
    """I -> ı, İ -> i dönüşümüyle küçük harfe çevirir."""
    return text.replace("I", "ı").replace("İ", "i").lower()


def normalize(text: str) -> str:
    """Bir sosyal medya mesajını model girdisine uygun hale getirir."""
    if not isinstance(text, str):
        return ""

    text = turkish_lower(text)
    text = _URL_RE.sub(" url ", text)
    text = _MENTION_RE.sub(" @user ", text)
    text = _HASHTAG_RE.sub(r" \1 ", text)
    text = _PUNCT_RE.sub(" ", text)
    text = _SPACE_RE.sub(" ", text)
    return text.strip()
