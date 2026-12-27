"""Tunable constants, precompiled regular expressions and word lists shared by every module."""

import re  # the regular expressions below are compiled once at import time

# --------------------------------------------------------------------------
# Tunable constants (change these to adapt the heuristics)
# --------------------------------------------------------------------------
TAB_WIDTH = 4  # a tab becomes this many spaces, so indentation can be compared as plain numbers
MAX_HEADING_LEN = 100  # a line longer than this is prose and can never be a heading
WRAP_JOIN_RATIO = 0.6  # a line at least this fraction of the wrap width is treated as hard-wrapped
MIN_WRAP = 50  # below this width the file is considered "short lines" (poem, list): never join lines
CODE_INDENT = 4  # leading spaces that mark an indented code block or quote
SENTENCE_END = ('.', ',', ';', '!')  # a line ending like this is a sentence, not a heading
TEXT_SUFFIXES = {'.txt', '.text'}  # extensions picked up when a directory is given as input

# --------------------------------------------------------------------------
# Precompiled regular expressions (compiled once at import: faster than compiling per line)
# --------------------------------------------------------------------------
FENCE_RE = re.compile(r'^\s*(```|~~~)\s*([\w+-]*)\s*$')  # ``` or ~~~ fence; group 2 = language tag
RULE_RE = re.compile(r'^\s*([-=*_~#])(?:\s*\1){2,}\s*$')  # 3+ identical characters alone on a line
SETEXT_RE = re.compile(r'^\s*(=|-)\1{2,}\s*$')  # "====" or "----" underline below a heading
BORDER_RE = re.compile(r'^[\s|+:=-]*[-=][\s|+:=-]*$')  # decoration such as +---+---+ or |---|---|
BULLET_RE = re.compile(  # bullet item: indent, marker, text
    r'^(\s*)([-*+\u2022\u25E6\u25AA\u2023\u25CF\u25CB\u25A0\u25A1\u2013])\s+(\S.*)$')
ORDERED_RE = re.compile(  # numbered/lettered item: "1." "1)" "a)" "b."
    r'^(\s*)(\d{1,3}[.)]|[A-Za-z]\)|[a-z]\.)\s+(\S.*)$')
NUM_HEADING_RE = re.compile(r'^(\d+(?:\.\d+)+)\.?\s+(\S.*)$')  # multi-level outline: 1.1  2.3.4
SINGLE_NUM_HEADING_RE = re.compile(r'^(?:\d{1,3}|[IVXLC]+)[.)]\s+(\S.*)$')  # "1. Intro" or "IV. Intro"
KEYWORD_HEADING_RE = re.compile(  # "Chapter 3: Title", "Part II", "Appendix A", ...
    r'^(part|book|chapter|appendix|lesson|unit|section|article)\s+'
    r'([0-9]+|[ivxlcdm]+|[a-z]|one|two|three|four|five|six|seven|eight|nine|ten)\b'
    r'\s*[:.\-\u2013\u2014]?\s*(.*)$', re.I)
KEYWORD_LEVELS = {  # raw level of each keyword: smaller = higher in the hierarchy
    'part': 2, 'book': 2, 'chapter': 3, 'appendix': 3, 'lesson': 3, 'unit': 3,
    'section': 4, 'article': 4}
CALLOUT_RE = re.compile(  # "Note: text", "Warning: text", ...
    r'^(note|warning|tip|important|caution|attention|info)\s*:\s*(\S.*)$', re.I)
URL_RE = re.compile(  # one capturing group, so re.split alternates text / link / text / link
    r'(https?://[^\s<>]+|www\.[^\s<>]+|[\w.+-]+@[\w-]+(?:\.[\w-]+)+)')
CODE_HINT_RE = re.compile(  # features that make a line look like source code
    r'[{};]\s*$'  # ends with a brace or semicolon
    r'|^\s*(?:def|class|import|public|private|static|void|SELECT|INSERT|CREATE|UPDATE|DELETE)\b'
    r'|^\s*(?:#include|\$ |>>> )'  # C include, shell prompt, Python prompt
    r'|\w\(.*\)\s*[;:{]?\s*$'  # function call or definition
    r'|\s(?:==|!=|=>|->|\+=)\s'  # typical operators
    r'|^\s*[\w.]+\s*=\s*\S')  # assignment
NUM_CELL_RE = re.compile(r'^[+\-$\u20ac\u00a3]?\s?\d[\d.,\s]*%?$')  # numeric table cell: 12, 3.5, 40%, $9
NUM_START_RE = re.compile(r'^\d+[.)](\s|$)')  # a line that Markdown would read as "1. item"
LINE_START_RE = re.compile(r'^(#{1,6}(\s|$)|[-+](\s|$)|={3,}\s*$|-{3,}\s*$)')  # heading/bullet/rule lookalikes
QUOTE_RE = re.compile(r'^\s*((?:>\s?)+)(.*)$')  # quote prefix (possibly nested) and its text
SPACE_SPLIT_RE = re.compile(r'\s{2,}')  # 2+ spaces separate the columns of a space-aligned table

STOPWORDS = frozenset({  # words allowed to stay lowercase in a Title Case heading
    'a', 'an', 'the', 'and', 'or', 'of', 'in', 'on', 'for', 'to', 'with', 'by', 'at',
    'from', 'vs', 'as', 'is', 'et', 'de', 'la', 'le', 'les', 'du', 'des', 'en'})
KNOWN_HEADINGS = frozenset({  # standalone words that are almost always section titles
    'abstract', 'introduction', 'overview', 'background', 'summary', 'conclusion',
    'conclusions', 'references', 'bibliography', 'acknowledgements', 'acknowledgments',
    'appendix', 'contents', 'table of contents', 'methodology', 'methods', 'results',
    'discussion', 'preface', 'foreword', 'glossary', 'index', 'faq', 'notes', 'objectives',
    'requirements', 'usage', 'installation', 'features', 'license', 'changelog', 'contact'})
