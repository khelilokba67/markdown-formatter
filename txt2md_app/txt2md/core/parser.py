"""Stage 2: the parser that groups normalized text lines into structural blocks."""

from typing import List, Optional, Tuple  # type hints

from .constants import (  # patterns and thresholds used by the detectors
    BORDER_RE, CALLOUT_RE, CODE_INDENT, FENCE_RE, KEYWORD_HEADING_RE, KEYWORD_LEVELS,
    KNOWN_HEADINGS, MAX_HEADING_LEN, NUM_HEADING_RE, RULE_RE, SENTENCE_END, SETEXT_RE,
    SINGLE_NUM_HEADING_RE, BULLET_RE, ORDERED_RE)
from .detect import guess_language, is_title_case, looks_like_code, split_cells  # helpers
from .models import Block, ListItem  # output containers
from .textio import indent_of  # indentation measure

class Parser:
    """Walks the lines once and groups them into blocks using ordered detectors."""

    def __init__(self, lines: List[str]) -> None:
        self.lines = lines  # normalized input; every detector reads from it
        self.n = len(lines)  # cached length, used in every loop bound
        self.pos = 0  # index of the next unread line (advanced by parse)
        self.blocks: List[Block] = []  # output, in document order
        self.last_level = 2  # raw level of the latest heading; used by "Label:" headings

    # ---- main loop --------------------------------------------------------
    def parse(self) -> List[Block]:
        """Run the detectors in priority order at each position until the text is consumed."""
        handlers = (  # order matters: the first detector that recognizes the line wins
            self._fence, self._rule, self._setext, self._table, self._numbered_heading,
            self._list, self._code, self._quote, self._callout, self._heading)
        while self.pos < self.n:  # until every line is consumed
            if not self.lines[self.pos].strip():  # blank lines only separate blocks
                self.pos += 1  # skip it
                continue  # look at the next line
            for handler in handlers:  # try each detector
                result = handler(self.pos)  # returns (block, new_position) or None
                if result is not None:  # recognized
                    break  # stop trying: first match wins
            else:  # no detector matched
                result = self._paragraph(self.pos)  # plain text is the default block
            block, self.pos = result  # store the block and jump past its lines
            if block.kind == 'heading':  # remember the heading depth
                self.last_level = block.level  # needed by 'Label:' headings
            self.blocks.append(block)  # keep document order
        return self.blocks  # finished structure

    # ---- helpers ----------------------------------------------------------
    @staticmethod
    def _marker(line: str) -> Optional[Tuple[int, str, str, str]]:
        """Return (indent, kind, label, text) if the line starts a list item, else None."""
        m = BULLET_RE.match(line)  # try bullet markers first
        if m:  # it is a bullet
            return len(m.group(1)), 'bullet', m.group(2), m.group(3)  # indent, kind, marker, text
        m = ORDERED_RE.match(line)  # then numbered / lettered markers
        if m:  # it is an ordered item
            label = m.group(2)  # e.g. "3." or "b)"
            kind = 'number' if label[0].isdigit() else 'letter'  # digits -> real numbering
            return len(m.group(1)), kind, label, m.group(3)  # indent, kind, marker, text
        return None  # not a list line

    def _context(self, pos: int) -> Tuple[bool, bool, bool, bool]:
        """Look around a line: (prev_blank, next_blank, has_body_after, next_is_list_item)."""
        prev_blank = pos == 0 or not self.lines[pos - 1].strip()  # blank (or nothing) above
        k = pos + 1  # first line below
        next_blank = k >= self.n or not self.lines[k].strip()  # blank (or nothing) below
        while k < self.n and not self.lines[k].strip():  # skip the blank gap
            k += 1  # move to the next content line
        has_body = k < self.n  # True when text follows the line
        next_is_list = has_body and self._marker(self.lines[k]) is not None  # a list follows
        return prev_blank, next_blank, has_body, next_is_list  # facts used by the heading rules

    # ---- detectors: each returns (Block, next_pos) or None ---------------------
    def _fence(self, pos: int):
        """Existing ``` fenced code block: copy it verbatim."""
        m = FENCE_RE.match(self.lines[pos])  # opening fence?
        if not m:  # no
            return None  # let other detectors try
        fence, j, body = m.group(1), pos + 1, []  # fence characters, scan index, code lines
        while j < self.n and not self.lines[j].strip().startswith(fence):  # until the closing fence
            body.append(self.lines[j])  # keep each line untouched
            j += 1  # next line
        return Block('code', lang=m.group(2), lines=body), min(j + 1, self.n)  # skip the closing fence too

    def _rule(self, pos: int):
        """A line of ---, ***, ___ or === becomes a horizontal rule."""
        if RULE_RE.match(self.lines[pos]):  # separator line
            return Block('rule'), pos + 1  # one line consumed
        return None  # not a rule

    def _setext(self, pos: int):
        """'Title' underlined by ==== (H1) or ---- (H2) becomes a heading."""
        if pos + 1 >= self.n:  # no line below to be an underline
            return None  # cannot be a setext heading
        m = SETEXT_RE.match(self.lines[pos + 1])  # underline on the next line?
        line = self.lines[pos]  # candidate text
        if not m or len(line.strip()) > MAX_HEADING_LEN or self._marker(line) is not None:  # not a heading
            return None  # underline missing, text too long, or it is a list item
        if m.group(1) == '=' and not self.blocks:  # first block underlined with ===
            return Block('heading', text=line.strip(), level=1, is_title=True), pos + 2  # document title
        return Block('heading', text=line.strip(), level=2 if m.group(1) == '=' else 3), pos + 2  # section

    def _table(self, pos: int):
        """Consecutive lines with the same number of columns (pipes or 2+ spaces) become a table."""
        rows, j, width = [], pos, None  # collected rows, scan index, column count of the table
        while j < self.n:  # scan forward
            line = self.lines[j]  # current line
            if not line.strip():  # a blank line ends the table
                break  # stop scanning
            if BORDER_RE.match(line):  # +---+---+ style decoration carries no data
                j += 1  # skip it
                continue  # keep scanning
            piped = '|' in line  # pipe-delimited row?
            if (indent_of(line) >= CODE_INDENT and not piped) or self._marker(line) is not None:  # code or list
                break  # not a table row
            cells = split_cells(line)  # split into cells
            limit = 60 if piped else 40  # long cells mean prose, not a table
            if len(cells) < 2 or any(len(c) > limit for c in cells):  # not row-like
                break  # table ends here
            if width is None:  # first row fixes the column count
                width = len(cells)  # remember it
            elif len(cells) != width:  # inconsistent column count
                break  # table ends here
            rows.append(cells)  # accept the row
            j += 1  # next line
        if len(rows) < 2:  # need a header and at least one data row
            return None  # not a table
        return Block('table', rows=rows), j  # the first row will be the header

    def _numbered_heading(self, pos: int):
        """'1.2 Methods' or '3. Results' (alone between blank lines) become headings, not list items."""
        raw = self.lines[pos]  # original line
        s = raw.strip()  # without indentation
        if len(s) > MAX_HEADING_LEN or indent_of(raw) >= CODE_INDENT:  # too long or code-like
            return None  # not a heading
        prev_blank, next_blank, has_body, next_is_list = self._context(pos)  # surroundings
        if not prev_blank or s.endswith(SENTENCE_END):  # must start a block and not read like a sentence
            return None  # not a heading
        m = NUM_HEADING_RE.match(s)  # multi-level number such as 1.1 / 2.3.4
        if m:  # outline number found
            first = m.group(2)[0]  # first character of the title part
            if first.isupper() or first.isdigit():  # "3.14 is pi" (lowercase) is rejected
                return Block('heading', text=s, level=3 + m.group(1).count('.')), pos + 1  # deeper number = deeper level
            return None  # looks like prose
        m = SINGLE_NUM_HEADING_RE.match(s)  # single-level "1." / "IV."
        if m and next_blank and has_body and not next_is_list and len(s) <= 70 and m.group(1)[0].isupper():
            return Block('heading', text=s, level=3), pos + 1  # followed by body text, so not a list
        return None  # leave it to the list detector

    def _list(self, pos: int):
        """Bullet / numbered items, with nesting by indentation and wrapped continuation lines."""
        if self._marker(self.lines[pos]) is None:  # not a list start
            return None  # nothing to do
        items: List[ListItem] = []  # collected entries
        stack: List[int] = []  # indentation of each open nesting level
        j = pos  # scan index
        while j < self.n:  # scan forward
            line = self.lines[j]  # current line
            if not line.strip():  # blank line: does the list continue after it?
                k = j  # look ahead from here
                while k < self.n and not self.lines[k].strip():  # skip blanks
                    k += 1  # next line
                if k < self.n and self._marker(self.lines[k]) is not None:  # another item follows
                    j = k  # loose list: jump over the blank gap
                    continue  # process that item
                break  # list is over
            m = self._marker(line)  # is this line a new item?
            if m is not None:  # yes
                indent, kind, label, text = m  # unpack the marker info
                while stack and indent < stack[-1]:  # shallower than before: close deeper levels
                    stack.pop()  # leave one nesting level
                if not stack or indent > stack[-1]:  # deeper than before: open a level
                    stack.append(indent)  # remember this indentation
                items.append(ListItem(len(stack) - 1, kind, label, text))  # depth = open levels - 1
                j += 1  # next line
                continue  # keep scanning
            last = items[-1]  # entry the line may continue
            ind = indent_of(line)  # its indentation
            wrapped = ind == 0 and line[0].islower() and not last.text.endswith(('.', '!', '?', ':', ';'))  # flush-left wrap
            if ind > stack[-1] or wrapped:  # continuation of the previous item
                last.text += ' ' + line.strip()  # glue it to the item text
                j += 1  # next line
                continue  # keep scanning
            break  # something else: the list ends
        return Block('list', items=items), j  # j = first line after the list

    def _code(self, pos: int):
        """A run of lines indented 4+ spaces is a code block (if it looks like code) or a quote."""
        if indent_of(self.lines[pos]) < CODE_INDENT:  # not indented enough
            return None  # not an indented block
        j, body = pos, []  # scan index and collected lines
        while j < self.n:  # scan forward
            ln = self.lines[j]  # current line
            if ln.strip() and indent_of(ln) >= CODE_INDENT:  # still indented
                body.append(ln)  # part of the block
                j += 1  # next line
            elif not ln.strip():  # blank line inside the block?
                k = j  # look ahead from here
                while k < self.n and not self.lines[k].strip():  # skip blanks
                    k += 1  # next line
                if k < self.n and indent_of(self.lines[k]) >= CODE_INDENT:  # block resumes
                    body.extend([''] * (k - j))  # keep the blank lines
                    j = k  # continue at the resumed text
                else:  # block ended
                    break  # stop scanning
            else:  # a flush-left line ends the block
                break  # stop scanning
        cut = min(indent_of(ln) for ln in body if ln.strip())  # common indentation to remove
        body = [ln[cut:] if ln.strip() else '' for ln in body]  # dedent, keep relative indentation
        if looks_like_code(body):  # source code
            return Block('code', lang=guess_language('\n'.join(body)), lines=body), j  # fenced block
        if len([ln for ln in body if ln.strip()]) >= 2:  # indented prose of 2+ lines = quotation
            return Block('quote', lines=['> ' + ln.strip() if ln.strip() else '>' for ln in body]), j  # quote
        return None  # one indented line: typewriter paragraph or centered title

    def _quote(self, pos: int):
        """Lines starting with '>' are already a blockquote; keep them as one."""
        if not self.lines[pos].lstrip().startswith('>'):  # not a quote line
            return None  # nothing to do
        j, body = pos, []  # scan index and collected lines
        while j < self.n and self.lines[j].lstrip().startswith('>'):  # consecutive quote lines
            body.append(self.lines[j].strip())  # keep the line
            j += 1  # next line
        return Block('quote', lines=body), j  # the whole quote

    def _callout(self, pos: int):
        """'Note: ...', 'Warning: ...' paragraphs become a labelled blockquote."""
        if not self._context(pos)[0]:  # must start a block
            return None  # not a callout
        para, end = self._paragraph(pos)  # read the paragraph the label belongs to
        m = CALLOUT_RE.match(para.lines[0])  # label at the start of its first line?
        if not m:  # no label
            return None  # ordinary paragraph (re-read later by the default path)
        lines = [m.group(2)] + para.lines[1:]  # remove the label from the text
        return Block('callout', label=m.group(1).capitalize(), lines=lines), end  # callout block

    def _heading(self, pos: int):
        """Single-line heading heuristics for unnumbered text (title, keywords, CAPS, 'Label:', Title Case)."""
        raw = self.lines[pos]  # original line
        s = raw.strip()  # without indentation (centered titles are indented)
        if len(s) > MAX_HEADING_LEN:  # too long
            return None  # prose
        prev_blank, next_blank, has_body, next_is_list = self._context(pos)  # surroundings
        if not prev_blank or self._marker(raw) is not None:  # must start a block and not be a list item
            return None  # not a heading
        ends_sentence = s.endswith(SENTENCE_END)  # reads like a sentence
        words = len(s.split())  # word count
        plain = s.rstrip(':').strip()  # text without a trailing colon
        m = KEYWORD_HEADING_RE.match(s)  # "Chapter 1", "Part II", ...
        if m and not ends_sentence and words <= 12 and has_body:  # short and followed by content
            return Block('heading', text=s, level=KEYWORD_LEVELS[m.group(1).lower()]), pos + 1  # keyword level
        if plain.lower() in KNOWN_HEADINGS and has_body:  # "Introduction", "Conclusion", ...
            return Block('heading', text=plain, level=3), pos + 1  # section heading
        if not self.blocks and next_blank and not ends_sentence:  # very first line of the document
            return Block('heading', text=plain, level=1, is_title=True), pos + 1  # document title
        letters = [c for c in s if c.isalpha()]  # letters only, ignoring digits/punctuation
        if len(letters) >= 3 and s == s.upper() and next_blank and has_body and not ends_sentence:  # ALL CAPS
            return Block('heading', text=s, level=3), pos + 1  # section heading
        label_like = words == 1 and s[0].isupper() or is_title_case(plain)  # "Ingredients:" yes, "The main steps are:" no
        if s.endswith(':') and words <= 6 and label_like and (next_blank or next_is_list) and has_body:  # label heading
            return Block('heading', text=plain, level=min(self.last_level + 1, 6)), pos + 1  # child of last heading
        if next_blank and has_body and not ends_sentence and not s.endswith(':') and len(s) <= 60 and is_title_case(s):
            return Block('heading', text=s, level=4), pos + 1  # Title Case line: minor heading
        return None  # ordinary text

    def _paragraph(self, pos: int):
        """Default block: consecutive text lines up to a blank line or the start of another structure."""
        out, j = [], pos  # collected lines and scan index
        while j < self.n:  # scan forward
            ln = self.lines[j]  # current line
            if not ln.strip():  # blank line ends the paragraph
                break  # stop scanning
            if j > pos:  # the first line is always accepted (guarantees progress)
                if FENCE_RE.match(ln) or RULE_RE.match(ln) or self._marker(ln) is not None or ln.lstrip().startswith('>'):
                    break  # another structure begins here
                if j + 1 < self.n and SETEXT_RE.match(self.lines[j + 1]):  # this line is underlined: it is a heading
                    break  # let the setext detector handle it
            out.append(ln.strip())  # keep the text without indentation
            j += 1  # next line
        return Block('paragraph', lines=out), j  # j = first line after the paragraph
