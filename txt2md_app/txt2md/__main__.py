"""Entry point for `python -m txt2md`: no arguments opens the window, arguments run the command line."""

import sys  # command-line arguments and exit code


def _run() -> int:
    """Choose the interface according to the command line (called once, at the bottom)."""
    if len(sys.argv) == 1:  # started without arguments: the person wants the window
        from .gui.app import run  # imported lazily so the CLI works even without customtkinter installed
        run()  # blocks until the window is closed
        return 0  # normal exit
    from .cli.main import main  # arguments present: behave like a command-line tool
    return main()  # exit code of the conversion


if __name__ == '__main__':  # only when executed, not when imported
    sys.exit(_run())  # hand the exit code to the shell
