"""Shared school and address text normalization for search and research joins."""
import re


ALIASES = {
    "st": "street", "rd": "road", "dr": "drive", "ave": "avenue",
    "blvd": "boulevard", "cres": "crescent", "pl": "place", "ct": "court",
    "pkwy": "parkway", "nd": "", "th": "",
}


def normalize_search(value):
    text = re.sub(r"[^a-z0-9]+", " ", str(value).casefold()).strip()
    text = re.sub(r"\b(\d+)(st|nd|rd|th)\b", r"\1", text)
    return " ".join(ALIASES.get(token, token) for token in text.split())
