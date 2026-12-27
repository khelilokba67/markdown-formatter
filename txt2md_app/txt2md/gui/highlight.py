"""Markdown syntax colouring of the output pane (colours come from the chart tokens, so they match both appearances)."""

import re  # recognises list markers and links

from .theme import resolve  # hex colour of a token for the current appearance

MAX_HIGHLIGHT_LINES = 4000  # above this size colouring is skipped to keep the window responsive
TAG_ROLES = {'heading': 'chart_heading', 'code': 'chart_code', 'quote': 'text_muted',  # tag name -> colour token
             'table': 'chart_table', 'list': 'chart_list', 'link': 'chart_link'}  # six tags are enough to read the structure
LINK_RE = re.compile(r'\[[^\]\n]+\]\([^)\n]+\)|<[^>\s]+>')  # [text](url) and <autolink> forms


def apply_colours(text, markdown: str, enabled: bool = True) -> None:
    """Tag the lines of `markdown` inside the tkinter Text widget `text` (headings, code, quotes, tables, list markers, links); enabled=False only clears the tags."""
    for tag, role in TAG_ROLES.items():  # define every tag with the colour of the active appearance
        text.tag_configure(tag, foreground=resolve(role))  # colour of this tag
        text.tag_remove(tag, '1.0', 'end')  # forget earlier use of the tag
    if not enabled:  # Settings > Editor > Syntax colors is off
        for tag in TAG_ROLES:  # remove every tag so the text shows in the plain text colour
            text.tag_remove(tag, '1.0', 'end')  # forget earlier use of the tag
        return  # nothing to colour
    lines = markdown.split('\n')  # work line by line
    if len(lines) > MAX_HIGHLIGHT_LINES:  # too big: plain text is fine
        return  # skip colouring
    in_code = False  # True between ``` fences
    for number, line in enumerate(lines, start=1):  # Tk line numbers start at 1
        tag = None  # whole-line tag chosen for this line
        if line.startswith('```'):  # fence line
            in_code = not in_code  # enter or leave a code block
            tag = 'code'  # fences look like code
        elif in_code:  # inside a block
            tag = 'code'  # the whole line is code
        elif line.startswith('#'):  # heading line
            tag = 'heading'  # the whole line gets the heading colour
        elif line.startswith('>'):  # quote or callout
            tag = 'quote'  # quotes are shown muted
        elif line.startswith('|'):  # table row
            tag = 'table'  # table rows share one colour
        else:  # maybe a list item or a line with links
            marker = re.match(r'\s*(?:- |\d+\. )', line)  # bullet or number at the start
            if marker:  # found
                text.tag_add('list', f'{number}.0', f'{number}.{marker.end()}')  # colour only the marker
            for link in LINK_RE.finditer(line):  # links inside ordinary text
                text.tag_add('link', f'{number}.{link.start()}', f'{number}.{link.end()}')  # colour the link
        if tag:  # a whole-line tag was chosen
            text.tag_add(tag, f'{number}.0', f'{number}.end')  # colour the line
