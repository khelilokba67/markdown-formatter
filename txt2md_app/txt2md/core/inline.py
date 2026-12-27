"""Inline helpers: escaping Markdown characters and creating links without altering the text."""

import re  # pattern matching and substitution

from .constants import LINE_START_RE, NUM_START_RE, URL_RE  # detection patterns

def escape_plain(piece: str) -> str:
    """Backslash-escape characters Markdown would otherwise interpret."""
    piece = piece.replace('\\', '\\\\')  # the escape character itself goes first
    piece = re.sub(r'([`*\[\]<>])', r'\\\1', piece)  # code ticks, emphasis, link brackets, HTML angle brackets
    piece = re.sub(r'(?<![A-Za-z0-9])_|_(?![A-Za-z0-9])', r'\\_', piece)  # underscores, except inside words (snake_case)
    return piece  # text that renders exactly as typed


def format_link(token: str) -> str:
    """Turn a detected URL or e-mail into a Markdown link, leaving trailing punctuation outside."""
    trail = ''  # punctuation that belongs to the sentence, not to the link
    while token and (token[-1] in '.,;:!?\'"' or (token[-1] == ')' and token.count(')') > token.count('('))):
        trail = token[-1] + trail  # move the character out of the link
        token = token[:-1]  # shrink the link candidate
    if '@' in token and not token.startswith(('http', 'www')):  # an e-mail address
        link = f'<{token}>'  # autolink form
    elif token.startswith('www.'):  # a URL without scheme
        link = f'[{token}](https://{token})'  # add the scheme so the link is clickable
    else:  # a full http(s) URL
        link = f'<{token}>'  # autolink form: no escaping needed inside <>
    return link + escape_plain(trail)  # re-attach the sentence punctuation


def escape_inline(text: str) -> str:
    """Escape plain text and convert URLs/e-mails to links (the inline pass for all text)."""
    pieces = URL_RE.split(text)  # even indexes = plain text, odd indexes = detected links
    out = []  # converted pieces, joined at the end
    for idx, piece in enumerate(pieces):  # walk text and links in order
        out.append(format_link(piece) if idx % 2 else escape_plain(piece))  # links vs text
    return ''.join(out)  # reassembled line


def escape_line_start(line: str) -> str:
    """Neutralize line beginnings that Markdown would turn into headings, lists or rules."""
    if NUM_START_RE.match(line):  # "1. text" would become a list item
        return re.sub(r'^(\d+)([.)])', r'\1\\\2', line)  # escape the dot: "1\. text"
    if LINE_START_RE.match(line):  # "# x", "- x", "---", "===" lookalikes
        return '\\' + line  # escape the first character
    return line  # nothing special at the start
