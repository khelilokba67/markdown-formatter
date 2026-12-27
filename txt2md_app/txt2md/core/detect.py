"""Small detection helpers: code recognition, language guess, table cells, Title Case test."""

import re  # pattern matching
from typing import List  # type hints

from .constants import CODE_HINT_RE, SPACE_SPLIT_RE, STOPWORDS  # patterns and word lists

def looks_like_code(lines: List[str]) -> bool:
    """True when at least half of the non-blank lines carry code features."""
    content = [ln for ln in lines if ln.strip()]  # ignore blank lines
    if not content:  # nothing to judge
        return False  # blank block is not code
    hits = sum(1 for ln in content if CODE_HINT_RE.search(ln))  # lines that look like code
    return hits / len(content) >= 0.5  # majority vote


def guess_language(code: str) -> str:
    """Guess a fenced-block language tag from a few telltale tokens ('' when unsure)."""
    if re.search(r'^\s*(def |import \w+|from \w+ import|print\()', code, re.M):  # Python keywords
        return 'python'  # tag for syntax highlighting
    if '#include' in code:  # C / C++ preprocessor
        return 'c'  # C-family highlighting
    if re.search(r'\b(public|private)\s+(static\s+)?(class|void|int|String)\b', code):  # Java declarations
        return 'java'  # Java highlighting
    if re.search(r'\b(SELECT|INSERT INTO|CREATE TABLE|UPDATE)\b', code):  # SQL statements
        return 'sql'  # SQL highlighting
    if re.match(r'^\s*[{\[]', code) and code.rstrip().endswith(('}', ']')):  # JSON shape
        return 'json'  # JSON highlighting
    if re.search(r'^\s*\$ ', code, re.M):  # shell prompt
        return 'bash'  # shell highlighting
    return ''  # unknown: plain fenced block


def split_cells(line: str) -> List[str]:
    """Split one text line into table cells, using pipes or runs of 2+ spaces as separators."""
    stripped = line.strip()  # indentation is not part of the first cell
    if '|' in stripped:  # pipe-delimited row
        return [c.strip() for c in stripped.strip('|').split('|')]  # outer pipes carry no cell
    return [c.strip() for c in SPACE_SPLIT_RE.split(stripped)]  # space-aligned row


def is_title_case(text: str) -> bool:
    """True for short lines such as 'Getting Started With Python' (most words capitalized)."""
    words = text.split()  # tokens of the line
    if not 2 <= len(words) <= 10:  # one word is ambiguous, more than ten is prose
        return False  # not a heading candidate
    content = [w for w in words if w.lower() not in STOPWORDS]  # ignore small connecting words
    if not content:  # only stopwords
        return False  # nothing capitalizable
    capped = sum(1 for w in content if w[0].isupper() or w[0].isdigit())  # capitalized content words
    return words[0][0].isupper() and capped / len(content) >= 0.8  # starts uppercase, 80% capitalized
