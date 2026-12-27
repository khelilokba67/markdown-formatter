"""PyInstaller entry point of the console tool (txt2md-cli.exe)."""

import sys  # exit code

from txt2md.cli.main import main  # absolute import, see gui_entry.py

if __name__ == '__main__':  # the frozen app runs this file as __main__
    sys.exit(main())  # pass the exit code to the shell
