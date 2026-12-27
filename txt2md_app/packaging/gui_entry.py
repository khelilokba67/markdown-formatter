"""PyInstaller entry point of the windowed app (txt2md.exe). Keep it tiny: all logic lives in the txt2md package."""

from txt2md.gui.app import run  # absolute import: this script sits outside the package, so relative imports would fail

if __name__ == '__main__':  # the frozen app runs this file as __main__
    run()  # opens the window and blocks until it is closed
