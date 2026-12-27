"""Table of contents generation (anchors and nested links)."""

import re  # anchor cleanup
from typing import List  # type hints

from .models import Block  # headings are read from the blocks

def slugify(text: str, seen: dict) -> str:
    """GitHub-style anchor for a heading; duplicates get -1, -2, ... suffixes."""
    slug = re.sub(r'[^\w\- ]', '', text.lower()).strip().replace(' ', '-')  # lowercase, drop punctuation, spaces -> hyphens
    count = seen.get(slug, 0)  # how many times this anchor was already produced
    seen[slug] = count + 1  # record the use
    return slug if count == 0 else f'{slug}-{count}'  # make duplicates unique


def build_toc(blocks: List[Block]) -> str:
    """Build a nested table of contents from the (normalized) headings."""
    seen: dict = {}  # anchors already used (shared by all headings, title included)
    entries = []  # (level, text, anchor) for every listed heading
    for b in blocks:  # document order
        if b.kind != 'heading':  # only headings
            continue  # skip other blocks
        slug = slugify(b.text, seen)  # anchor; must also be computed for the title to stay in sync
        if not b.is_title:  # the title itself is not listed
            entries.append((b.level, b.text, slug))  # keep the entry
    if not entries:  # no headings: no TOC
        return ''  # caller skips the insertion
    top = min(level for level, _, _ in entries)  # shallowest level = no indentation
    lines = ['## Table of Contents', '']  # TOC heading and blank line
    for level, text, slug in entries:  # one bullet per heading
        label = text.replace('[', '\\[').replace(']', '\\]')  # brackets would break the link syntax
        lines.append('    ' * (level - top) + f'- [{label}](#{slug})')  # indentation mirrors the hierarchy
    return '\n'.join(lines)  # complete TOC
