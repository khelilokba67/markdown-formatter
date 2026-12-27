"""Conversion API: text in, Markdown out; file and folder handling. Used by the CLI and the GUI."""

import datetime  # date for the optional front matter
import sys  # warnings on stderr
from pathlib import Path  # file paths
from typing import Iterator, List, Optional, Tuple  # type hints

from .constants import TEXT_SUFFIXES  # extensions accepted in folders
from .headings import normalize_heading_levels  # stage 3
from .models import Options  # switches
from .parser import Parser  # stage 2
from .render import render_block  # stage 4
from .textio import estimate_wrap_width, normalize_lines, read_text  # stage 1
from .toc import build_toc  # optional table of contents

def convert_text(raw: str, source_name: str, opts: Options) -> str:
    """Full conversion of one document: text in, Markdown out."""
    lines = normalize_lines(raw)  # stage 1: clean and split
    if not lines:  # empty file
        return ''  # nothing to write
    wrap = estimate_wrap_width(lines)  # needed to decide which line breaks are real
    blocks = Parser(lines).parse()  # stage 2: structure
    normalize_heading_levels(blocks)  # stage 3: clean heading hierarchy
    parts = [render_block(b, wrap, opts.raw_inline) for b in blocks]  # stage 4: Markdown per block
    if opts.toc:  # table of contents requested
        toc = build_toc(blocks)  # built from the normalized headings
        if toc:  # at least one heading
            parts.insert(1 if blocks[0].is_title else 0, toc)  # right after the title, else at the top
    doc = '\n\n'.join(parts) + '\n'  # blank line between blocks, single final newline
    if opts.front_matter:  # YAML header requested
        title = next((b.text for b in blocks if b.is_title), Path(source_name).stem)  # title or file name
        safe = title.replace('\\', '\\\\').replace('"', '\\"')  # keep the YAML string valid
        head = f'---\ntitle: "{safe}"\nsource: "{source_name}"\nconverted: {datetime.date.today().isoformat()}\n---\n\n'
        doc = head + doc  # header goes first
    return doc  # final Markdown


# --------------------------------------------------------------------------
# File-system layer and command-line interface
# --------------------------------------------------------------------------
def convert_file(src: Path, dst: Path, opts: Options) -> str:
    """Convert one file on disk; returns 'converted' or 'skipped'."""
    if dst.exists() and not opts.force:  # never destroy an existing file silently
        return 'skipped'  # the caller reports it
    md = convert_text(read_text(src, opts.encoding), src.name, opts)  # read, then convert
    dst.parent.mkdir(parents=True, exist_ok=True)  # create the output folder if missing
    with dst.open('w', encoding='utf-8', newline=opts.newline) as fh:  # UTF-8; LF unless the options ask for CRLF (same on every OS)
        fh.write(md)  # write the result
    return 'converted'  # success


def collect_inputs(paths: List[str], recursive: bool) -> Iterator[Tuple[Path, Path]]:
    """Yield (file, root) pairs; root is the base used to rebuild relative output paths."""
    for p in paths:  # each command-line argument
        path = Path(p)  # string -> Path
        if path.is_dir():  # a folder: take its text files
            pattern = '**/*' if recursive else '*'  # recurse into sub-folders only with -r
            for f in sorted(path.glob(pattern)):  # deterministic order
                if f.is_file() and f.suffix.lower() in TEXT_SUFFIXES:  # .txt / .text only
                    yield f, path  # keep the folder as the root
        elif path.is_file():  # an explicit file: accepted whatever its extension
            yield path, path.parent  # the file's folder is the root
        else:  # does not exist
            print(f'warning: {p} not found', file=sys.stderr)  # report, keep going


def target_path(src: Path, root: Path, out_dir: Optional[Path]) -> Path:
    """Where the .md file of `src` must be written (shared by the CLI and the GUI)."""
    base = out_dir / src.relative_to(root) if out_dir else src  # mirror the folder layout inside the output folder
    return base.with_suffix('.md')  # the converted file always carries the .md extension
