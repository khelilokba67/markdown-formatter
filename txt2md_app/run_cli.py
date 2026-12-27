"""Developer launcher for the command line:  python run_cli.py notes.txt --toc"""

import sys  # exit code

from txt2md.cli.main import main  # the CLI entry point (needs no third-party package)

if __name__ == '__main__':  # only when executed directly
    sys.exit(main())  # pass the exit code to the shell
