"""Developer launcher for the window:  python run_gui.py   (or press F5 in VS Code).

It makes sure customtkinter is installed (first launch only), then opens the same window the packaged app opens.
The packaged build does NOT use this file: it starts from packaging/gui_entry.py and never installs anything.
"""

import importlib.util  # checks whether a package is installed without importing it
import subprocess  # runs pip
import sys  # interpreter path and exit messages

TK_HELP = (  # tkinter ships with Python itself, so pip cannot supply it
    'Python was installed without tkinter, which the window needs.\n'
    '  Windows : re-run the Python installer -> Modify -> tick "tcl/tk and IDLE".\n'
    '  Ubuntu/Debian : sudo apt install python3-tk\n'
    '  Fedora : sudo dnf install python3-tkinter\n'
    '  macOS (Homebrew) : brew install python-tk\n'
    'The command line still works without it:  python run_cli.py notes.txt')


def ensure_dependencies() -> None:
    """Exit with a clear message if tkinter is missing; install the packages of requirements.txt if they are missing."""
    if importlib.util.find_spec('tkinter') is None:  # tkinter cannot be installed with pip, so only explain
        sys.exit(TK_HELP)  # message + exit code 1
    if importlib.util.find_spec('customtkinter') is not None:  # already installed: nothing to do
        return  # continue to the window
    print('First launch: installing customtkinter (one time only)...', flush=True)  # tell the person why it pauses
    for extra in ([], ['--user']):  # normal install first, then a per-user install (no admin rights needed)
        cmd = [sys.executable, '-m', 'pip', 'install', '--disable-pip-version-check', *extra, 'customtkinter>=5.2.2,<7']  # pip call
        if subprocess.run(cmd).returncode == 0:  # installed into the interpreter that runs this script
            return  # continue to the window
    sys.exit('Could not install customtkinter automatically (no internet?).\n'  # explain the manual way
             f'Run this once, then start the app again:\n  "{sys.executable}" -m pip install -r requirements.txt')


if __name__ == '__main__':  # only when executed directly
    ensure_dependencies()  # dependencies first
    from txt2md.gui.app import run  # imported after the check, because it needs customtkinter
    run()  # opens the window and blocks until it is closed
