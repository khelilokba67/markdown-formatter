"""Data containers passed between the parser, the renderers and the interfaces."""

from dataclasses import dataclass, field  # compact containers
from typing import List, Optional  # type hints

@dataclass
class ListItem:
    """One bullet or numbered entry, flattened with its nesting depth."""
    depth: int  # 0 = top level, 1 = nested once, ...; drives the indentation when rendered
    kind: str  # 'bullet', 'number' or 'letter'; decides which marker is written
    label: str  # original marker text ("-", "3.", "b)"); kept so numbers/letters are not lost
    text: str  # item text; wrapped continuation lines are appended to it


@dataclass
class Block:
    """One structural element of the document (heading, paragraph, list, ...)."""
    kind: str  # 'heading' | 'paragraph' | 'list' | 'code' | 'table' | 'quote' | 'rule' | 'callout'
    text: str = ''  # heading text
    level: int = 0  # raw heading level (normalized later by normalize_heading_levels)
    lang: str = ''  # language tag of a code block
    label: str = ''  # callout label ("Note", "Warning", ...)
    is_title: bool = False  # True for the document title (becomes the single H1)
    lines: List[str] = field(default_factory=list)  # paragraph / code / quote / callout lines
    items: List[ListItem] = field(default_factory=list)  # list entries
    rows: List[List[str]] = field(default_factory=list)  # table rows, header first


@dataclass
class Options:
    """Command-line switches, passed unchanged down to every conversion step."""
    toc: bool = False  # insert a table of contents built from the headings
    front_matter: bool = False  # prepend a YAML header (title, source, date)
    raw_inline: bool = False  # keep the text as is: input already contains Markdown syntax
    force: bool = False  # overwrite an existing .md file
    newline: str = '\n'  # line ending written to .md files: '\n' (LF, default) or '\r\n' (CRLF)
    encoding: Optional[str] = None  # force an input encoding instead of auto-detecting
