"""Formatted view: draws the Markdown that txt2md produces (headings, lists, tables, code, callouts, links) in a Text widget."""

import re  # block and inline patterns
import webbrowser  # opens http, https and mailto links

from ..core.toc import slugify  # the same anchor rule the table of contents uses, so its links can jump to headings
from .theme import TYPE, resolve, ui_scale  # colours of the current appearance and the DPI factor

ESCAPABLE = '\\`*_{}[]()#+-.!|<>~'  # characters the converter protects with a backslash
OPENABLE = ('http://', 'https://', 'mailto:')  # link targets the app will open (nothing else is ever launched)
HEADING_RE = re.compile(r'^(#{1,6})\s+(.*?)\s*#*\s*$')  # "## Title"
ITEM_RE = re.compile(r'^(\s*)([-*+]|\d+\.)\s+(.*)$')  # "- item" or "3. item" (indent = nesting)
TABLE_SEP_RE = re.compile(r'^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$')  # "| --- | ---: |"
INLINE_RE = re.compile(
    r'(?P<code>`[^`\n]+`)'  # `code`
    r'|(?P<bold>\*\*[^*\n]+\*\*)'  # **bold**
    r'|(?P<italic>(?<![\w*])\*[^*\s][^*\n]*\*(?![\w*])|(?<!\w)_[^_\s][^_\n]*_(?!\w))'  # *italic* or _italic_
    r'|(?P<link>\[(?P<ltext>[^\]\n]+)\]\((?P<href>[^)\s]+)\))'  # [text](target)
    r'|(?P<auto><(?P<target>[^>\s]+)>)')  # <https://...> or <name@example.com>


def protect(text: str) -> str:
    """Swap backslash escapes for private-use characters so the inline patterns cannot mistake them for markup."""
    return re.sub(r'\\(.)', lambda m: chr(0xE000 + ESCAPABLE.index(m.group(1))) if m.group(1) in ESCAPABLE else m.group(0), text)  # \* becomes one hidden character


def restore(text: str) -> str:
    """Turn the private-use characters back into the characters they stand for."""
    return ''.join(ESCAPABLE[ord(ch) - 0xE000] if 0xE000 <= ord(ch) < 0xE000 + len(ESCAPABLE) else ch for ch in text)  # \uE002 becomes *


def inline_segments(text: str) -> list:
    """Split one line into (display text, kind, target) pieces; kind is text, bold, italic, code or link."""
    text = protect(text)  # escapes are neutralised first
    pieces, pos = [], 0  # result list and the scan position
    for match in INLINE_RE.finditer(text):  # every markup occurrence in order
        if match.start() > pos:  # plain text before it
            pieces.append((restore(text[pos:match.start()]), 'text', None))  # keep it as it is
        kind = match.lastgroup  # which alternative matched
        if kind == 'code':  # `code`
            pieces.append((restore(match.group()[1:-1]), 'code', None))  # drop the ticks
        elif kind == 'bold':  # **bold**
            pieces.append((restore(match.group()[2:-2]), 'bold', None))  # drop the stars
        elif kind == 'italic':  # *italic* or _italic_
            pieces.append((restore(match.group()[1:-1]), 'italic', None))  # drop the marker
        elif kind == 'link':  # [text](target)
            pieces.append((restore(match.group('ltext')), 'link', match.group('href')))  # label and target
        else:  # autolink <target>
            target = match.group('target')  # url or e-mail
            href = target if target.startswith(('http://', 'https://', 'mailto:')) else 'mailto:' + target  # e-mails need a scheme
            pieces.append((restore(target), 'link', href))  # the address is its own label
        pos = match.end()  # continue after it
    if pos < len(text):  # trailing plain text
        pieces.append((restore(text[pos:]), 'text', None))  # keep it
    return pieces  # ordered pieces


def plain(text: str) -> str:
    """The text a person sees for a Markdown line (markup removed); used to size table columns and to build anchors."""
    return ''.join(piece for piece, _kind, _target in inline_segments(text))  # join the display texts


def open_external(href: str) -> None:
    """Open a web or mail link in the default application; other schemes are ignored on purpose."""
    if href.startswith(OPENABLE):  # only these are launched
        webbrowser.open(href)  # system browser or mail client


class MarkdownView:
    """Draws Markdown into a tkinter Text widget with tags; call render() for each new text, clear() to go back to source mode."""

    def __init__(self, text_widget, fonts) -> None:
        self.text = text_widget  # the tk.Text that shows the result (the inner widget of a CTkTextbox)
        self.fonts = fonts  # family names come from the application's Fonts object
        self._links = 0  # counter that gives every link its own tag
        self._list_open = False  # True while the last block written was a list item (its last line still needs the gap below)
        self._scale = 1.0  # DPI factor of the current render

    # ------------------------------------------------------------------ public
    def clear(self) -> None:
        """Remove every tag and anchor mark so the widget can show plain source text again."""
        for tag in self.text.tag_names():  # all tags that exist
            if tag != 'sel':  # the selection tag is built in and must stay
                self.text.tag_delete(tag)  # forget it
        for mark in self.text.mark_names():  # all marks
            if mark.startswith('anchor:'):  # our heading anchors
                self.text.mark_unset(mark)  # forget it
        self._links = 0  # link tags start again

    def render(self, markdown: str) -> None:
        """Replace the widget content with the formatted version of `markdown`."""
        t = self.text  # short alias
        self._scale = ui_scale(t)  # DPI factor used for every size below
        self.clear()  # no leftovers of an earlier render or of source colouring
        self._list_open = False  # no list is open at the start
        self._configure_tags()  # block and inline looks for the current appearance
        t.delete('1.0', 'end')  # empty the widget
        lines = markdown.split('\n')  # work line by line
        seen, i, n = {}, 0, len(lines)  # anchor counters, position, line count
        if lines and lines[0].strip() == '---':  # YAML front matter at the very top
            end = next((k for k in range(1, n) if lines[k].strip() == '---'), None)  # closing line
            if end:  # complete block
                for k in range(1, end):  # key: value lines
                    t.insert('end', lines[k] + '\n', ('front',))  # shown small and muted
                t.insert('end', '\n', ('front',))  # gap after it
                i = end + 1  # continue after the block
        while i < n:  # walk through the remaining lines
            line = lines[i]  # current line
            if line.strip() and not ITEM_RE.match(line):  # a block other than a list item starts here
                self._close_list()  # give the finished list its gap
            if not line.strip():  # blank lines only separate blocks
                i += 1  # skip it
            elif line.startswith('```'):  # fenced code block
                i = self._code(lines, i)  # consumes up to the closing fence
            elif HEADING_RE.match(line):  # heading
                self._heading(line, seen)  # one line
                i += 1  # next line
            elif line.lstrip().startswith('|') and i + 1 < n and TABLE_SEP_RE.match(lines[i + 1]):  # table: header row plus separator row
                i = self._table(lines, i)  # consumes all rows
            elif line.strip() == '---':  # horizontal rule
                t.insert('end', '\u2500' * 36 + '\n', ('rule', 'p'))  # a thin line made of box characters
                i += 1  # next line
            elif line.startswith('>'):  # quote or callout
                i = self._quote(lines, i)  # consumes consecutive quote lines
            elif ITEM_RE.match(line):  # list item
                self._item(line)  # one line (nesting comes from the indent)
                i += 1  # next line
            else:  # paragraph: join following plain lines
                j = i  # collect until a blank line or another block starts
                while j < n and lines[j].strip() and not self._starts_block(lines, j):  # still part of the paragraph
                    j += 1  # include the line
                self._inline(' '.join(s.strip() for s in lines[i:max(j, i + 1)]), ('p',))  # one flowing paragraph
                t.insert('end', '\n', ('p',))  # paragraph gap
                i = max(j, i + 1)  # continue after the paragraph
        self._close_list()  # a list at the very end of the text also gets its gap
        t.edit_reset()  # formatting is not part of the undo history

    # ------------------------------------------------------------------ tags
    def _font(self, family: str, px: float, *style: str) -> tuple:
        """Tk font tuple at a real pixel size (negative size means pixels)."""
        return (family, -round(px * self._scale), *style)  # style words: bold, italic

    def _configure_tags(self) -> None:
        """Define every tag; sizes derive from the type scale, colours from the active appearance."""
        t, s, f = self.text, self._scale, self.fonts  # aliases
        base = int(self.fonts.prose.cget('size'))  # reading size of body text in px (follows Settings > Editor text size)
        k = base / TYPE['lead']  # headings grow and shrink with it
        ui, mono = f.ui_family, f.mono_family  # font families
        text, muted = resolve('text'), resolve('text_muted')  # colours
        t.tag_configure('p', spacing3=round(10 * s))  # paragraph gap
        for level, (px, before) in enumerate([(28, 18), (22, 16), (19, 14), (17, 12), (16, 12), (16, 12)], start=1):  # h1 to h6
            t.tag_configure(f'h{level}', font=self._font(ui, px * k, 'bold'), spacing1=round(before * s), spacing3=round(6 * s),
                            foreground=muted if level == 6 else text)  # larger and bolder toward h1
        t.tag_configure('bold', font=self._font(ui, base, 'bold'))  # **bold**
        t.tag_configure('italic', font=self._font(ui, base, 'italic'))  # *italic*
        t.tag_configure('code', font=self._font(mono, base - 2), background=resolve('surface_2'))  # `code`
        t.tag_configure('codeblock', font=self._font(mono, base - 3), background=resolve('surface_2'), lmargin1=round(14 * s),
                        lmargin2=round(14 * s), rmargin=round(14 * s))  # fenced block
        t.tag_configure('codeend', spacing3=round(12 * s))  # gap after the block
        t.tag_configure('quote', lmargin1=round(18 * s), lmargin2=round(18 * s), foreground=muted)  # quotes are indented and muted (no coloured bar)
        t.tag_configure('callout', lmargin1=round(12 * s), lmargin2=round(12 * s), rmargin=round(12 * s),
                        background=resolve('brand_tint'))  # "Note:" blocks get a tinted background
        t.tag_configure('table', font=self._font(mono, base - 3))  # table rows use the monospace face so columns align
        t.tag_configure('thead', font=self._font(mono, base - 3, 'bold'))  # header row
        t.tag_configure('rule', foreground=resolve('border_strong'))  # horizontal rule
        t.tag_configure('front', font=self._font(mono, base - 4), foreground=muted)  # front matter
        t.tag_configure('listend', spacing3=round(18 * s))  # extra gap below the last item of a list (items themselves sit 4 px apart)
        for level in range(6):  # list nesting levels
            left = round((16 + level * 22) * s)  # bullet position
            t.tag_configure(f'li{level}', lmargin1=left, lmargin2=left + round(18 * s), tabs=(left + round(18 * s),), spacing3=round(4 * s))  # hanging indent
        t.tag_raise('listend')  # tags created later win, so the gap tag must be raised above the list tags that also set spacing3

    # ------------------------------------------------------------------ blocks
    def _starts_block(self, lines: list, k: int) -> bool:
        """True when line k begins something other than paragraph text."""
        line = lines[k]  # the line
        return bool(line.startswith(('```', '>')) or HEADING_RE.match(line) or ITEM_RE.match(line) or line.strip() == '---'
                    or (line.lstrip().startswith('|') and k + 1 < len(lines) and TABLE_SEP_RE.match(lines[k + 1])))  # any block opener

    def _inline(self, text: str, base_tags: tuple) -> None:
        """Insert one line of inline Markdown with bold, italic, code and clickable links."""
        for piece, kind, target in inline_segments(text):  # each styled piece
            tags = list(base_tags)  # block-level tags apply to every piece
            if kind in ('bold', 'italic', 'code') and not any(tag.startswith('h') for tag in base_tags):  # headings keep their own font
                tags.append(kind)  # inline style
            elif kind == 'link' and target:  # clickable text
                tag = f'link{self._links}'  # a tag per link remembers its target
                self._links += 1  # next link gets a new tag
                self.text.tag_configure(tag, foreground=resolve('brand_text'), underline=True)  # link look (colour plus underline)
                self.text.tag_bind(tag, '<Button-1>', lambda _e, h=target: self._follow(h))  # click opens or jumps
                self.text.tag_bind(tag, '<Enter>', lambda _e: self.text.configure(cursor='hand2'))  # pointing hand
                self.text.tag_bind(tag, '<Leave>', lambda _e: self.text.configure(cursor='xterm'))  # normal text cursor
                tags.append(tag)  # apply it
            self.text.insert('end', piece, tuple(tags))  # insert the styled piece

    def _follow(self, href: str) -> None:
        """Handle a click: '#anchor' jumps to the heading, web and mail links open outside the app."""
        if href.startswith('#'):  # a table-of-contents link
            mark = 'anchor:' + href[1:]  # heading marks are named after their slug
            if mark in self.text.mark_names():  # the heading exists
                self.text.yview(mark)  # scroll so the heading is at the top
        else:  # an outside link
            open_external(href)  # only http, https and mailto are launched

    def _heading(self, line: str, seen: dict) -> None:
        """Insert a heading and remember its anchor position."""
        match = HEADING_RE.match(line)  # level and text
        level, title = len(match.group(1)), match.group(2)  # 1..6 and the text
        mark = 'anchor:' + slugify(plain(title), seen)  # unique anchor name, computed once (duplicates get -1, -2 like in the table of contents)
        self.text.mark_set(mark, 'end-1c')  # position where the heading starts
        self.text.mark_gravity(mark, 'left')  # the mark stays before the heading text
        self._inline(title, (f'h{level}',))  # heading text (links and code still work)
        self.text.insert('end', '\n', (f'h{level}',))  # end of the heading line

    def _item(self, line: str) -> None:
        """Insert one list item; four spaces of indent make one nesting level (as the converter writes them)."""
        match = ITEM_RE.match(line)  # indent, marker, text
        level = min(5, len(match.group(1).replace('\t', '    ')) // 4)  # nesting level 0..5
        marker = match.group(2)  # "-" or "3."
        bullet = '\u2022' if marker in '-*+' else marker  # bullets for unordered lists, the number itself for ordered ones
        tag = f'li{level}'  # indent tag of this level
        self.text.insert('end', bullet + '\t', (tag,))  # marker, then a tab to the text column
        self._inline(match.group(3), (tag,))  # item text
        self.text.insert('end', '\n', (tag,))  # end of the item
        self._list_open = True  # a list is being written

    def _close_list(self) -> None:
        """Add the gap below a finished list by tagging its last line (items themselves are packed tightly)."""
        if not self._list_open:  # no list to close
            return  # nothing to do
        self._list_open = False  # closed now
        last = int(self.text.index('end-1c').split('.')[0]) - 1  # number of the last line that holds text
        if last >= 1:  # the widget has at least one line
            self.text.tag_add('listend', f'{last}.0', f'{last}.end+1c')  # the item line including its newline

    def _code(self, lines: list, i: int) -> int:
        """Insert a fenced code block; returns the index of the first line after it."""
        j = i + 1  # first line inside the fence
        body = []  # code lines
        while j < len(lines) and not lines[j].startswith('```'):  # until the closing fence
            body.append(lines[j])  # keep the line unchanged
            j += 1  # next line
        for k, code_line in enumerate(body or ['']):  # at least one (empty) line so the block is visible
            last = k == len(body or ['']) - 1  # the last line also gets the gap below
            self.text.insert('end', (code_line or ' ') + '\n', ('codeblock', 'codeend') if last else ('codeblock',))  # monospace on a tinted background
        return j + 1  # skip the closing fence

    def _quote(self, lines: list, i: int) -> int:
        """Insert consecutive '>' lines as a quote, or as a tinted callout when they start with a bold label."""
        j = i  # collect the quote lines
        body = []  # text without the '>' prefix
        while j < len(lines) and lines[j].startswith('>'):  # still quoted
            body.append(lines[j][1:].strip())  # remove '>' and spaces
            j += 1  # next line
        tag = 'callout' if body and re.match(r'\*\*[^*]+:\*\*', body[0]) else 'quote'  # "> **Note:** ..." is a callout
        for text in body:  # one displayed line per source line
            self._inline(text, (tag,))  # inline styling works inside quotes
            self.text.insert('end', '\n', (tag,))  # line end
        self.text.insert('end', '\n', ('p',))  # gap after the block
        return j  # first line after the quote

    def _table(self, lines: list, i: int) -> int:
        """Insert a table as aligned monospace rows with a rule under the header; returns the next line index."""
        def cells(row: str) -> list:  # split one row into plain cell texts
            parts = row.strip().strip('|').split('|')  # outer pipes removed
            return [plain(c.strip()) for c in parts]  # display text of each cell
        header = cells(lines[i])  # header cells
        aligns = ['right' if c.strip().endswith(':') else 'left' for c in lines[i + 1].strip().strip('|').split('|')]  # alignment per column
        rows, j = [], i + 2  # body rows follow the separator
        while j < len(lines) and lines[j].strip().startswith('|'):  # until the table ends
            rows.append(cells(lines[j]))  # one row
            j += 1  # next line
        count = len(header)  # number of columns
        widths = [max(len(header[c]), *(len(r[c]) for r in rows if c < len(r))) if rows else len(header[c]) for c in range(count)]  # widest cell per column

        def fmt(row: list) -> str:  # pad every cell to its column width
            out = []  # padded cells
            for c in range(count):  # each column
                cell = row[c] if c < len(row) else ''  # missing cells are empty
                out.append(cell.rjust(widths[c]) if aligns[min(c, len(aligns) - 1)] == 'right' else cell.ljust(widths[c]))  # alignment
            return ' \u2502 '.join(out)  # thin vertical rules between columns

        self.text.insert('end', fmt(header) + '\n', ('table', 'thead'))  # header row in bold
        self.text.insert('end', '\u2500\u253c\u2500'.join('\u2500' * w for w in widths) + '\n', ('table',))  # rule under the header, crossing the column separators
        for row in rows:  # body rows
            self.text.insert('end', fmt(row) + '\n', ('table',))  # one line per row
        self.text.insert('end', '\n', ('p',))  # gap after the table
        return j  # first line after the table
