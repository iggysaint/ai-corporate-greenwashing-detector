"""Text segmentation shared by claim extraction and evidence retrieval."""

import re
import statistics
from functools import lru_cache
from typing import FrozenSet, List, Optional, Tuple

# A sentence ends at . ! or ? followed by space and a capital, digit, quote or bullet. A digit before the full
# stop must still end the sentence ("...in 2024. We aim..."): decimals such as 12.4 never contain a space.
_BOUNDARY = re.compile(r"(?<=[.!?])[\"'”’)]?\s+(?=[A-Z0-9\"'“‘(•])")

# Full stops that don't end a sentence
_ABBREVIATION = re.compile(
    r"(?:\b(?:Inc|Ltd|Corp|Co|Plc|LLC|No|Nos|Mr|Mrs|Ms|Dr|Prof|Hon|St|vs|approx|e\.g|i\.e|etc|Fig|Sec|Art|Vol|cf|U\.S|U\.K)"
    r"|\b[A-Z])\.$"
)
_BULLET = re.compile(r"^\s*(?:[•●▪◦‣■–]|\(?[a-z0-9]{1,2}[.)])\s+")
_WORD = re.compile(r"[a-z0-9%.]+")
_VERB = re.compile(
    r"\b(?:is|are|was|were|be|been|has|have|had|will|must|aims?|commits?|supports?|provides?|maintains?|grew|rose|fell|cut|"
    r"makes?|made|spent|paid|gave|began|built|(?!based|related|limited|continued|extended|detailed|combined)[a-z]{2,}ed)\b"
)
_INDEX_CODE = re.compile(r"\b(?:GRI\s+\d+|SASB\s+[A-Z]|\d{1,3}-\d{1,2}(?=\s+[A-Z]))")

# The auditor's standard statement about its own ethics rules. It appears in every annual report and says nothing
# about the company, yet it mentions a "code of ethics".
AUDITOR_WORDING = re.compile(
    r"\bcode\s+of\s+ethics\s+for\s+professional\s+accountants\b|\bethics\s+standards\s+board\s+for\s+accountants\b|"
    r"\bother\s+ethical\s+responsibilities\b|\bwe\s+have\s+audited\b|\bwe\s+are\s+independent\s+of\s+the\b", re.I
)
# Descriptions of a director's career
BIOGRAPHY = re.compile(
    r"\b(?:he|she)\s+(?:is|was|has|had|holds?|served|joined|worked|started)\b|\byears[’']?\s+(?:of\s+)?(?:\w+\s+){0,2}experience\b|"
    r"\b(?:chartered\s+accountant|mba|bachelor|master[’']?s\s+degree)\b", re.I
)
# Sentences that only say where something else is written
POINTER = re.compile(
    r"\b(?:can|may)\s+be\s+(?:found|accessed|viewed)\s+(?:in|on|at)\b|\b(?:further|more)\s+(?:details?|information)\s+(?:is|are|can|about|on)\b|"
    r"\bsee\s+(?:page|note|section|appendix)\b|\bp\d{1,3}\s+(?:to|and|-|–)\s+\d{1,3}\b", re.I
)

# Sentences that hedge, forecast the world, or describe other people's goals. They use the words of a commitment
# ("net zero by 2050") without the company promising or reporting anything, so they are neither claims nor evidence.
# A company's own doubt about its own goal is not matched here: as evidence it is a useful caveat.
_WORLD = (
    r"(?:(?:the\s+)?world[’']s\s+(?:energy|electricity|population)|(?:global|worldwide|world)\s+(?:energy|electricity|emissions|demand|population|renewables?)|"
    r"total\s+(?:energy|renewable\s+energy|renewables)|energy\s+(?:demand|use\s+in\s+developed))"
)
_FORECAST = r"(?:is|are)\s+(?:expected|projected|forecast|anticipated)\s+to\s+(?:be|increase|grow|rise|reach|exceed|decline|fall|account)"
# Governments, regulators and treaties acting on their own. "We", "our" or a penalty makes it about the company: a fine
# is a caveat the reader should see. A country name counts only where it can't be the end of a company's name ("MTN Ghana").
_ABOUT_COMPANY = r"\b(?:we|our|violat\w+|fine[sd]?|penalt\w+|sued|lawsuit|notice\s+of|settle\w*)\b"
_PUBLIC_BODY = (
    r"(?:\b(?:(?:federal|national|state|local|canadian|chinese|indian|british|ghanaian)\s+governments?|governments?|european\s+(?:union|commission|parliament)|"
    r"eu(?:\s+commission|\s+parliament)?|epa|environmental\s+protection\s+agency|nuclear\s+regulatory\s+commission|nrc|congress|parliament|"
    r"regulators|(?:presidential|biden|trump)\s+administration|(?:participating|member|many)\s+(?:countries|states)|state\s+of\s+(?:new\s+|north\s+|south\s+)?\w+|"
    r"bank\s+of\s+ghana|ministry\s+of\s+\w+)|"
    r"(?:^|[,;]\s*|\b(?:in|and|while|when|that)\s+)(?:china|canada|brazil|india|japan|mexico|indonesia|australia|germany|france|california|ghana|nigeria|"
    r"south\s+africa|the\s+united\s+(?:states|kingdom)|the\s+u\.?[sk]\.?))"
)
_PUBLIC_ACT = (
    r"\s+(?:(?:has|have|had|will|would|is|are|also|recently|previously|now|currently)\s+){0,3}"
    r"(?:sets?|announced|introduced|adopted|enacted|passed|regulates?|requires?|mandates?|proposed|finali[sz]ed|issued|rolled\s+out|"
    r"(?:re)?committed|(?:aims?|intends?|plans?)\s+to|directed|end|responsible\s+for)\b"
)
DISCLAIMER = re.compile(
    r"\bactual\s+(?:future\s+)?(?:results|outcomes|performance)\b[^.]*?\b(?:differ|vary|depend)|\bactual\s+future\s+results\b|"
    # "future plans to reduce emissions ... are dependent on future market factors"
    r"\b(?:discussion\s+of|future\s+plans|statements)\b[^.]*\b(?:is|are)\s+(?:dependent|contingent|subject)\s+(?:up)?(?:on|to)\s+"
    r"(?:[a-z]+\s+){0,5}(?:risks?|uncertaint(?:y|ies)|assumptions|market\s+factors|factors)\b|"
    # "the Outlook does not project ... to meet net zero by 2050"
    r"\b(?:outlook|scenarios?|projections?|forecasts?|estimates?)\s+(?:does|do|did)\s+not\s+(?:attempt\s+to\s+|seek\s+to\s+|necessarily\s+)?"
    r"(?:project|predict|reflect|represent|assume|forecast|include)\b|"
    r"\bnot\s+(?:yet|currently)\s+on\s+(?:a|the)\s+(?:path|pathway|track)\s+to\b|"
    # what is expected of the world, unless "we" or "our" shows it is about the company
    rf"^(?!.*\b(?:we|our|us|corporation|company|project)\b)(?=.*\b{_WORLD}\b).*\b{_FORECAST}|"
    # "Africa contributes less than 3% of global CO2 emissions"
    r"^(?!.*\b(?:we|our|us|corporation|company|group)\b).*\d\s?(?:%|per\s?cent)\s+of\s+global\s+(?:[a-z0-9]+\s+){0,2}emissions|"
    r"\baverage\s+global\s+temperatures?\s+(?:reached|rose|exceeded)\b|"
    # goals set by governments, regulators and treaties
    r"\b(?:legislation|regulations?|laws|directives?)\s+that\s+(?:aims?|seeks?|intends?)\s+to\b|"
    r"^\W*(?:(?:accordingly|additionally|further(?:more)?|in\s+addition),?\s+)?(?:the\s+)?(?:parties\s+to\s+the\s+paris|paris\s+agreement\b|agreement\s+reached\s+in\s+paris|"
    r"eu\s+ets\b|white\s+house\b)|"
    rf"^(?!.*{_ABOUT_COMPANY})(?:\W*(?:the\s+)?(?:u\.?s\.?\s+)?epa\b|.*(?:{_PUBLIC_BODY}{_PUBLIC_ACT}|"
    # what a law or an emissions standard says
    r"\bact,\s+(?:which|that)\s+(?:requires?|regulates?|mandates?|sets?)\b|\bemissions?\s+(?:limits|standards)(?:,[^,]*,)?\s+(?:are|were)\b|"
    r"\b(?:federal|state|environmental|chemical)\s+(?:[a-z]+\s+){0,3}(?:laws|regulations|restrictions)\b.{0,50}\b(?:have\s+affected|continue\s+to)\b|"
    r"\bnational\s+targets\s+for\b|\b(?:un|united\s+nations)\b[^.]*\bsets\b[^.]*\bgoals\b))", re.I
)

# Notices that securities rules require: where a code is published, how waivers are announced, what is filed elsewhere.
# They say nothing about how the company behaves. "Adopted" or "available to all employees" does, so those are kept.
_GOVERNANCE_DOCUMENT = (
    r"\b(?:codes?\s+of\s+(?:\w+\s+){0,3}(?:conduct|ethics|integrity)|(?:governance|board)\s+(?:guidelines|principles)|charters|"
    r"policies\s+on\s+business\s+conduct|sustainability\s+report(?:s|ing)?)\b"
)
LEGAL_NOTICE = re.compile(
    r"\bincorporated\s+(?:herein\s+)?by\s+reference\b|\brequired\s+to\s+be\s+disclosed\s+by\b|\bitem\s+406\b|"
    rf"^(?=.*{_GOVERNANCE_DOCUMENT})(?:"
    r"(?!.*\badopted\b)(?=.*\b(?:available|posted|obtained|cop(?:y|ies)|found|website\s+includes)\b).*(?:\bweb\s?sites?\b|\bwww\.|https?:|\bin\s+print\b|\bfree\s+of\s+charge\b)|"
    r"(?=.*\b(?:amendments?|waivers?)\b).*\b(?:disclos\w*|post(?:ed)?|approved)\b|"
    r"(?:the\s+|certain\s+)?(?:other\s+)?information\b.*\b(?:proxy\s+statement|web\s?site)\b)", re.I
)

# The file name and time a print shop leaves at the edge of a page: "ANNUAL REPORT 2024.indd 28 06/02/2025 4:13 PM"
_PRINT_MARK = re.compile(r"^.{0,90}\.indd\s+\d+\s+\d{1,2}/\d{1,2}/\d{2,4}\s+\d{1,2}:\d{2}(?:\s*[AP]M)?\s*", re.I)
# At least three words in capitals, then a normal sentence. A company name in capitals is followed by a small letter.
_HEADING_PREFIX = re.compile(
    r"^((?:[A-Z][A-Z&’'()/-]+[,:]?\s+)(?:(?:[A-Z][A-Z&’'()/-]*|\d{1,6}|&|[-–—])[,:]?\s+){1,14}[A-Z\d][A-Z\d&’'()/-]*[,:.]?)\s+(?=[A-Z][a-z]+\s+[a-zA-Z])"
)

PASSAGE_CHARS = 480
_COMMON = set("with that this from have been their they them were which through dur year over more than report company plc ghana part".split())


def split_sentences(text: str) -> List[str]:
    """Split running text into sentences, collapsing internal line breaks."""
    return list(_sentences(text))


@lru_cache(maxsize=8192)
def _sentences(text: str) -> Tuple[str, ...]:
    # Every claim is compared with every paragraph, so the same text is split many times
    text = re.sub(r"\s+", " ", text).strip()
    sentences: List[str] = []
    start = 0
    for match in _BOUNDARY.finditer(text):
        candidate = text[start:match.start()]
        if _ABBREVIATION.search(candidate):
            continue
        sentences.append(text[start:match.end()].strip())
        start = match.end()
    sentences.append(text[start:].strip())
    # "CORPORATE GOVERNANCE REPORT 2024 The Bank is..." is a heading printed above a sentence
    parts = (p for s in sentences for p in (_HEADING_PREFIX.sub(r"\1\n", _PRINT_MARK.sub("", s), count=1).split("\n")))
    return tuple(p.strip() for p in parts if p.strip())


def rebuild_paragraphs(page_text: str) -> str:
    """Turn the hard-wrapped lines of a PDF page back into paragraphs separated by blank lines.

    PDFs store printed lines, not paragraphs. Read line by line, every line looks like its own passage and
    sentences are cut in half. Lines are joined unless one is clearly a heading or a list item.
    """
    lines = [ln.strip() for ln in page_text.split("\n")]
    lengths = [len(ln) for ln in lines if len(ln) > 20]
    typical = statistics.median(lengths) if lengths else 0
    paragraphs: List[str] = []
    current = ""

    def flush() -> None:
        nonlocal current
        if current:
            paragraphs.append(current)
        current = ""

    for line in lines:
        if not line:
            # Many PDFs put a blank line after every printed line: only trust it at the end of a sentence
            if current and current[-1] in ".!?:;":
                flush()
            continue
        if _BULLET.match(line):
            flush()
        elif current:
            last_line = current.rsplit("\n", 1)[-1]
            ends_sentence = last_line[-1] in ".!?:;,"
            short = len(last_line) < 0.6 * typical
            if short and (line[0].isupper() or line[0].isdigit()) and (not ends_sentence or last_line[-1] in ".!?:"):
                flush()  # a heading, a caption or the last line of a paragraph
        if current.endswith(("-", "\u2010", "\u00ad")) and line[:1].islower():
            current = current[:-1] + line  # word broken across two lines
        else:
            current = f"{current}\n{line}" if current else line
    flush()
    return "\n\n".join(re.sub(r"\s+", " ", p).strip() for p in paragraphs)


@lru_cache(maxsize=16384)
def _fingerprint(text: str) -> FrozenSet[str]:
    return frozenset(w.strip(".") for w in _WORD.findall(text.lower())) - {""}


def is_same_statement(a: str, b: str) -> bool:
    """True when two sentences are the same statement, allowing for small differences or one being cut short."""
    fa, fb = _fingerprint(a), _fingerprint(b)
    if not fa or not fb:
        return False
    shared, shorter = len(fa & fb), min(len(fa), len(fb))
    return shared / len(fa | fb) >= 0.8 or (shorter >= 10 and shared / shorter >= 0.95)


def is_same_fact(a: str, a_figure: Optional[str], b: str, b_figure: Optional[str]) -> bool:
    """True when two sentences report the same figure about the same thing in different words."""
    if not a_figure or not b_figure or not re.search(r"\d", a_figure):
        return False
    number_a, number_b = (re.search(r"[\d,.]*\d", f) for f in (a_figure, b_figure))
    if not number_b or number_a.group(0) != number_b.group(0):
        return False
    wa, wb = ({_stem(w) for w in re.findall(r"[a-z]{4,}", t.lower())} - _COMMON for t in (a, b))
    return len(wa & wb) >= 4 and len(wa & wb) >= 0.4 * min(len(wa), len(wb))


def _stem(word: str) -> str:
    return re.sub(r"(?:ing|ed|s)$", "", word)


def is_heading(text: str) -> bool:
    """A title or caption: short, no closing punctuation and nothing that reads as a verb.

    List items and results ("30% less water") are often written without a full stop, so they are not titles.
    """
    clean = text.strip()
    if clean.endswith(":") and not _VERB.search(clean):
        return True  # "A commitment to:" introduces a list without saying anything
    if _BULLET.match(clean) or re.search(r"\d\s?%|^Achieved\b", clean):
        return False
    if len(clean.split()) <= 5 and not _VERB.search(clean):
        return True  # the tail of a broken sentence
    return len(clean.split()) <= 14 and not re.search(r"[.!?][\"'”’)]?$", clean) and not _VERB.search(clean)


def is_table_or_index(text: str) -> bool:
    """A flattened table row or a reporting-standard index, whose numbers have lost their labels."""
    words = text.split()
    numbers = sum(1 for w in words if re.match(r"^[~(>$]*\d", w))
    if len(_INDEX_CODE.findall(text)) >= 2 or len(re.findall(r"\b[Aa]chieved\s+[-–—]", text)) >= 2:
        return True
    if re.search(r"\b\d{1,3}(?:,\d{3})+\s+\d{1,3}(?:,\d{3})+\b|(?:\b\d[\d,.]*\s+){4}\d", text):
        return True  # two amounts side by side are table columns
    is_sentence = bool(re.search(r"[.!?][\"'”’)]?$", text.strip()) and _VERB.search(text))
    share = numbers / max(len(words), 1)
    return not is_sentence and ((len(words) >= 10 and share >= 0.3) or (len(words) >= 25 and share >= 0.2))


def trim_to_terms(passage: str, terms: List[str]) -> str:
    """Drop sentences from the start and end that mention nothing the claim is about."""
    sentences = split_sentences(passage)
    relevant = [i for i, s in enumerate(sentences) if any(t in s.lower() for t in terms)]
    return " ".join(sentences[relevant[0]:relevant[-1] + 1]) if relevant else passage


@lru_cache(maxsize=8192)
def is_disclaimer(sentence: str) -> bool:
    """Whether a sentence is a disclaimer, a forecast, about someone else's goals or a legal notice. Asked again for every claim."""
    return bool(DISCLAIMER.search(sentence) or LEGAL_NOTICE.search(sentence))


def evidence_passages(paragraph: str, claim_text: str) -> List[str]:
    """Cut a paragraph into short passages, leaving out the claim itself.

    A statement can't be evidence for itself. Without this rule every claim would be "supported" by its own
    sentence, or by the same sentence repeated elsewhere in the report. Disclaimers are left out in the same way.
    """
    passages: List[str] = []
    current: List[str] = []
    for sentence in split_sentences(paragraph):
        if is_same_statement(sentence, claim_text) or is_disclaimer(sentence):
            if current:
                passages.append(" ".join(current))
            current = []
            continue
        if current and sum(len(s) + 1 for s in current) + len(sentence) > PASSAGE_CHARS:
            passages.append(" ".join(current))
            current = []
        current.append(sentence)
    if current:
        passages.append(" ".join(current))
    return passages
