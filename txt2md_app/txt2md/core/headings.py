"""Stage 3: turning raw heading levels into a clean hierarchy."""

from typing import List  # type hints

from .models import Block  # the blocks being normalized

def normalize_heading_levels(blocks: List[Block]) -> None:
    """Turn raw heading levels into a clean hierarchy: one H1, consecutive levels, no skipped depth."""
    headings = [b for b in blocks if b.kind == 'heading']  # only headings matter here
    if not headings:  # nothing to normalize
        return  # leave the blocks alone
    has_title = any(b.is_title for b in headings)  # a document title occupies H1
    base = 2 if has_title else 1  # first level available for the other headings
    used = sorted({b.level for b in headings if not b.is_title})  # distinct raw levels, shallow to deep
    mapping = {raw: min(base + i, 6) for i, raw in enumerate(used)}  # compress them into consecutive ranks
    prev = 0  # level of the previous heading, to prevent jumps such as H2 -> H4
    for b in headings:  # document order
        b.level = 1 if b.is_title else mapping[b.level]  # apply the mapping
        if b.level > prev + 1:  # skipped a level
            b.level = prev + 1  # pull it up to the next valid depth
        prev = b.level  # remember for the next heading
