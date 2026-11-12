"""D13: money judgment by agreement but no Notice of Judgment (LR02-TR58-20(C), ADR 0012)."""

import re

from courtside.packet import DocType, Packet
from courtside.prescan import NOT_APPLICABLE, RULES_VERSION, Flag, RuleResult, rule
from courtside.rules._helpers import documents

MAX_SNIPPET = 80
WINDOW = 4  # words before a match that we check for negation / "own"

# sentence splitting is simple: ";", "!", "?", newlines, and "." only before whitespace or the
# end (so "$1,200.50" stays whole). Abbreviations ("Mr. Smith") still split, and a sentence
# wrapped over two lines is read as two.
SENTENCE_BREAK = re.compile(r"\.(?=\s|$)|[;!?\n]")
NEGATIONS = {"no", "not", "none", "without", "waive", "waives", "waived", "waiving", "waiver"}
OWN = {"own"}

ARREARAGE = re.compile(r"\barrear(?:s|age|ages)\b", re.IGNORECASE)
# any "equaliz..." word counts, but only if the same sentence also names a payment, property or estate
EQUALIZ = re.compile(r"\bequaliz\w*\b", re.IGNORECASE)
EQUALIZ_CONTEXT = re.compile(r"\b(?:payments?|property|estate)\b", re.IGNORECASE)
ATTORNEY_FEES = re.compile(r"\battorney'?s?'?\s+fees?\b", re.IGNORECASE)

TEMPLATE = (
    'The agreement mentions {category_phrase} ("{snippet}"), but no Notice of Judgment is in the packet. '
    "LR02-TR58-20(C): a Notice of Judgment shall be e-filed when a money judgment is rendered by agreement."
)


def _sentences(text: str) -> list[str]:
    return [s for s in SENTENCE_BREAK.split(text) if s.strip()]


def _words_before(sentence: str, end: int) -> set[str]:
    """The last few words before a match, lowercased and stripped of punctuation."""
    words = sentence[:end].split()[-WINDOW:]
    return {w.strip(",:()\"'").lower() for w in words}


def _snippet(sentence: str) -> str:
    text = " ".join(sentence.split())
    return text if len(text) <= MAX_SNIPPET else text[: MAX_SNIPPET - 1] + "…"


def _hits(sentence: str, category: str) -> list[re.Match]:
    if category == "property equalization payment":
        return EQUALIZ.finditer(sentence) if EQUALIZ_CONTEXT.search(sentence) else []
    pattern = ARREARAGE if category == "child support arrearage" else ATTORNEY_FEES
    return pattern.finditer(sentence)


# order matters: with several categories we name the first one found
CATEGORIES = ("child support arrearage", "property equalization payment", "attorney fees")
# each phrase carries its own article so "attorney fees" doesn't read as "a attorney fees"
PHRASES = {
    "child support arrearage": "a child support arrearage",
    "property equalization payment": "a property equalization payment",
    "attorney fees": "attorney fees",
}


def _first_match(text: str) -> tuple[str, str] | None:
    sentences = _sentences(text)
    for category in CATEGORIES:
        blocked = NEGATIONS | OWN if category == "attorney fees" else NEGATIONS
        for sentence in sentences:
            for m in _hits(sentence, category):
                if _words_before(sentence, m.start()) & blocked:
                    continue
                return category, _snippet(sentence)
    return None


@rule("D13")
def check_d13(packet: Packet) -> RuleResult:
    agreements = [
        d
        for d in documents(packet, DocType.SETTLEMENT_AGREEMENT_AND_DECREE)
        if d.text and d.text.strip()
    ]
    if not agreements:
        return NOT_APPLICABLE
    if documents(packet, DocType.NOTICE_OF_JUDGMENT):
        return []
    for agreement in agreements:
        found = _first_match(agreement.text or "")
        if found:
            category, snippet = found
            return [
                Flag(
                    code="D13",
                    document=DocType.NOTICE_OF_JUDGMENT,
                    field=None,
                    evidence=TEMPLATE.format(category_phrase=PHRASES[category], snippet=snippet),
                    rules_version=RULES_VERSION,
                )
            ]
    return []
