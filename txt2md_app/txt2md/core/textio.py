"""Stage 1: reading a file from disk and cleaning its text."""

from pathlib import Path  # file paths
from typing import List, Optional  # type hints

from .constants import TAB_WIDTH  # tab expansion width

def read_text(path: Path, forced: Optional[str] = None) -> str:
    """Return the file content as str, detecting the encoding when none is forced."""
    raw = path.read_bytes()  # read bytes first: we, not Python, choose how to decode them
    if forced:  # the user imposed an encoding on the command line
        return raw.decode(forced)  # a wrong choice raises: silent corruption would break integrity
    if raw.startswith((b'\xff\xfe', b'\xfe\xff')):  # UTF-16 byte-order marks
        return raw.decode('utf-16')  # UTF-16 files cannot be read by the 8-bit codecs below
    for enc in ('utf-8-sig', 'cp1252'):  # strict UTF-8 first (drops a BOM), then Windows ANSI
        try:  # decoding fails loudly on invalid bytes, which is what makes the test reliable
            return raw.decode(enc)  # first encoding that works wins
        except UnicodeDecodeError:  # not this encoding: try the next one
            continue  # go to the next candidate
    return raw.decode('latin-1')  # maps every byte to a character, so it can never fail


def normalize_lines(raw: str) -> List[str]:
    """Clean the text and split it into lines ready for the parser."""
    text = raw.replace('\r\n', '\n').replace('\r', '\n')  # unify Windows/old-Mac line endings
    text = text.replace('\u00a0', ' ').replace('\u200b', '').replace('\ufeff', '')  # NBSP, zero-width chars
    text = text.replace('\f', '\n\n')  # a form feed (page break) becomes a paragraph break
    lines = [ln.expandtabs(TAB_WIDTH).rstrip() for ln in text.split('\n')]  # tabs -> spaces, drop trailing blanks
    while lines and not lines[0]:  # remove blank lines at the very top
        lines.pop(0)  # the parser expects the first line to hold content
    while lines and not lines[-1]:  # remove blank lines at the very bottom
        lines.pop()  # avoids a trailing empty block
    return lines  # parser input


def estimate_wrap_width(lines: List[str]) -> int:
    """Guess the column at which the source was hard-wrapped (90th percentile of line lengths)."""
    lengths = sorted(len(ln.strip()) for ln in lines if ln.strip())  # lengths of all non-blank lines
    if not lengths:  # empty document
        return 0  # nothing to estimate
    return lengths[min(len(lengths) - 1, int(len(lengths) * 0.9))]  # 90th percentile ignores short outliers


def indent_of(line: str) -> int:
    """Number of leading spaces of a line (tabs were already expanded)."""
    return len(line) - len(line.lstrip(' '))  # length difference = leading spaces
