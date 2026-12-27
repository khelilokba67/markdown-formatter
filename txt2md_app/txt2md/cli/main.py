"""Command-line interface: converts files and folders without opening a window."""

import argparse  # command-line parsing
import sys  # stderr and exit codes
from pathlib import Path  # file paths
from typing import List, Optional  # type hints

from .. import __version__  # version shown by --version (defined in txt2md/__init__.py)
from ..core.convert import collect_inputs, convert_file, target_path  # conversion API
from ..core.models import Options  # switches container


def build_parser() -> argparse.ArgumentParser:
    """Declare every command-line option (called once by main)."""
    ap = argparse.ArgumentParser(prog='txt2md', description='Convert plain-text files into structured Markdown.')  # parser
    ap.add_argument('inputs', nargs='+', help='text files and/or folders')  # what to convert
    ap.add_argument('-o', '--output', type=Path, help='output folder (default: next to each source)')  # destination
    ap.add_argument('-r', '--recursive', action='store_true', help='recurse into sub-folders')  # folder scan mode
    ap.add_argument('--toc', action='store_true', help='insert a table of contents')  # TOC switch
    ap.add_argument('--front-matter', action='store_true', help='add a YAML header')  # header switch
    ap.add_argument('--raw-inline', action='store_true', help='do not escape Markdown characters')  # input already has markdown
    ap.add_argument('-f', '--force', action='store_true', help='overwrite existing .md files')  # overwrite switch
    ap.add_argument('--encoding', help='force the input encoding (default: auto-detect)')  # encoding override
    ap.add_argument('--version', action='version', version=f'txt2md {__version__}')  # prints the version and exits
    return ap  # ready to parse arguments


def main(argv: Optional[List[str]] = None) -> int:
    """Run the converter from the command line; returns the process exit code."""
    args = build_parser().parse_args(argv)  # read sys.argv (or the given list)
    opts = Options(args.toc, args.front_matter, args.raw_inline, args.force, args.encoding)  # bundle the switches
    counts = {'converted': 0, 'skipped': 0, 'failed': 0}  # statistics for the final summary
    for src, root in collect_inputs(args.inputs, args.recursive):  # every input file
        dst = target_path(src, root, args.output)  # where the result goes
        if dst.resolve() == src.resolve():  # the source is already a .md file
            print(f'skipped {src} (already .md)')  # never overwrite the input
            counts['skipped'] += 1  # count it
            continue  # next file
        try:  # one bad file must not stop the batch
            status = convert_file(src, dst, opts)  # do the work
        except (OSError, UnicodeError) as exc:  # unreadable file or wrong encoding
            print(f'error: {src}: {exc}', file=sys.stderr)  # explain on stderr
            counts['failed'] += 1  # count it
            continue  # next file
        counts[status] += 1  # converted or skipped
        print(f'converted: {src} -> {dst}' if status == 'converted' else f'skipped {dst} (exists, use -f)')  # progress line
    print(f"done: {counts['converted']} converted, {counts['skipped']} skipped, {counts['failed']} failed")  # summary
    return 1 if counts['failed'] else 0  # non-zero exit code when something failed

