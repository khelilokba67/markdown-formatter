"""Stage 4: renderers that turn each block into Markdown text."""

import re  # hyphenation test
from typing import List  # type hints

from .constants import MIN_WRAP, NUM_CELL_RE, QUOTE_RE, WRAP_JOIN_RATIO  # thresholds and patterns
from .inline import escape_inline, escape_line_start  # inline protection
from .models import Block, ListItem  # block containers

def render_paragraph(lines: List[str], wrap_width: int, raw_inline: bool) -> str:
    """Join hard-wrapped lines into flowing text, keep real line breaks (verse, addresses)."""
    pieces = [ln if raw_inline else escape_inline(ln) for ln in lines]  # inline pass per line
    text = pieces[0]  # output built progressively
    for idx in range(1, len(pieces)):  # every following line
        prev_raw = lines[idx - 1]  # previous original line decides how to join
        if re.search(r'[A-Za-z]-$', prev_raw) and lines[idx][:1].islower():  # word split by a hyphen
            sep = ''  # glue the halves (the hyphen is kept: no data is lost)
        elif wrap_width >= MIN_WRAP and len(prev_raw) >= WRAP_JOIN_RATIO * wrap_width:  # near the wrap column
            sep = ' '  # it was only wrapped: join with a space
        else:  # short line: intentional break
            sep = '  \n'  # two trailing spaces = Markdown hard line break
        text += sep + pieces[idx]  # append the next line
    if raw_inline:  # user asked for untouched text
        return text  # no start-of-line escaping either
    return '\n'.join(escape_line_start(ln) for ln in text.split('\n'))  # protect each output line start


def render_list(items: List[ListItem], raw_inline: bool) -> str:
    """Write list entries with 4-space indentation per nesting level."""
    out = []  # one string per entry
    for it in items:  # in order
        pad = '    ' * it.depth  # indentation expresses the nesting
        text = it.text if raw_inline else escape_line_start(escape_inline(it.text))  # inline pass
        if it.kind == 'number':  # real numbering: keep the original number
            out.append(f'{pad}{it.label[:-1]}. {text}')  # "3)" becomes "3."
        elif it.kind == 'letter':  # Markdown has no lettered lists
            out.append(f'{pad}- **{it.label}** {text}')  # keep the letter as a bold label
        else:  # bullet of any style
            out.append(f'{pad}- {text}')  # normalized to "-"
    return '\n'.join(out)  # one line per entry


def render_table(rows: List[List[str]], raw_inline: bool) -> str:
    """Write a GitHub-flavored table: padded columns, numeric columns right-aligned."""
    ncols = len(rows[0])  # all rows have the same width (checked by the parser)
    body = [[(c if raw_inline else escape_inline(c)).replace('|', '\\|') for c in row] for row in rows]  # safe cells
    numeric = []  # one flag per column: True if every data cell is a number
    for col in range(ncols):  # column by column
        values = [rows[r][col] for r in range(1, len(rows)) if rows[r][col]]  # data cells only (header excluded)
        numeric.append(bool(values) and all(NUM_CELL_RE.match(v) for v in values))  # all numeric?
    widths = [max(3, max(len(row[col]) for row in body)) for col in range(ncols)]  # column widths (min 3 for ---)

    def fmt(row: List[str]) -> str:  # formats one row; closure over widths/numeric
        cells = [row[c].rjust(widths[c]) if numeric[c] else row[c].ljust(widths[c]) for c in range(ncols)]  # padding
        return '| ' + ' | '.join(cells) + ' |'  # pipes around each cell

    sep = '| ' + ' | '.join(('-' * (widths[c] - 1) + ':') if numeric[c] else '-' * widths[c] for c in range(ncols)) + ' |'  # alignment row
    return '\n'.join([fmt(body[0]), sep] + [fmt(r) for r in body[1:]])  # header, separator, data rows


def render_code(lines: List[str], lang: str) -> str:
    """Fence the code; use a longer fence if the code itself contains backticks."""
    body = '\n'.join(lines)  # code text exactly as found
    fence = '```'  # standard fence
    while fence in body:  # the code contains the fence: lengthen it
        fence += '`'  # one more backtick
    return f'{fence}{lang}\n{body}\n{fence}'  # opening fence, code, closing fence


def render_quote(lines: List[str], raw_inline: bool) -> str:
    """Rewrite quote lines with a clean '> ' prefix, keeping the nesting depth."""
    out = []  # converted lines
    for ln in lines:  # one by one
        m = QUOTE_RE.match(ln)  # split prefix and text
        depth = m.group(1).count('>')  # nesting depth = number of '>' characters
        text = m.group(2)  # quoted text
        if text and not raw_inline:  # inline pass
            text = escape_inline(text)  # escape and link
        out.append(('>' * depth + ' ' + text).rstrip())  # rebuilt line
    return '\n'.join(out)  # whole quote


def render_block(block: Block, wrap_width: int, raw_inline: bool) -> str:
    """Dispatch a block to its renderer (called once per block by convert_text)."""
    kind = block.kind  # which structure it is
    if kind == 'heading':  # '#' * level
        text = block.text if raw_inline else escape_inline(block.text)  # inline pass
        return '#' * block.level + ' ' + text  # ATX heading
    if kind == 'paragraph':  # flowing text
        return render_paragraph(block.lines, wrap_width, raw_inline)
    if kind == 'list':  # bullets / numbers
        return render_list(block.items, raw_inline)
    if kind == 'table':  # grid
        return render_table(block.rows, raw_inline)
    if kind == 'code':  # fenced code
        return render_code(block.lines, block.lang)
    if kind == 'quote':  # blockquote
        return render_quote(block.lines, raw_inline)
    if kind == 'callout':  # "> **Note:** text"
        body = render_paragraph(block.lines, wrap_width, raw_inline).split('\n')  # text lines
        body[0] = f'> **{block.label}:** ' + body[0]  # label on the first line
        body[1:] = ['> ' + ln for ln in body[1:]]  # quote prefix on the others
        return '\n'.join(body)  # finished callout
    return '---'  # 'rule'
