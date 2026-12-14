"""Text cleaning shared by training and serving, so the two can never drift apart."""

import hashlib
import re

_URL = re.compile(r"https?://\S+|www\.\S+")
_EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")
_MENTION = re.compile(r"@\w+")
_PLACEHOLDER = re.compile(r"<[^>]{1,40}>")  # e.g. <name>, <acc_num> in the ticket dataset
_NUMBER = re.compile(r"\b\d[\d,.:/-]*\b")
_NON_TEXT = re.compile(r"[^a-z0-9_'!?\s]")
_SPACES = re.compile(r"\s+")


def clean_text(text: str | None) -> str:
    """Lowercase and mask volatile tokens (URLs, emails, @handles, numbers).

    '!' and '?' are kept because they carry sentiment/urgency signal.
    """
    if not text:
        return ""
    t = str(text).lower()
    t = _URL.sub(" urltoken ", t)
    t = _EMAIL.sub(" emailtoken ", t)
    t = _MENTION.sub(" mentiontoken ", t)
    t = _PLACEHOLDER.sub(" placeholdertoken ", t)
    t = _NUMBER.sub(" numtoken ", t)
    t = _NON_TEXT.sub(" ", t)
    return _SPACES.sub(" ", t).strip()


def ticket_text(subject: str | None, body: str | None) -> str:
    return clean_text(f"{subject or ''} . {body or ''}")


def dedup_key(text: str | None) -> str:
    """Key for near-duplicate grouping: letters only, so punctuation/number/spacing variants collide."""
    letters = re.sub(r"[^a-z]+", " ", clean_text(text)).strip()
    return hashlib.md5(letters.encode()).hexdigest()
