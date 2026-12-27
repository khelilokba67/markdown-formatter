"""Crash reports for the windowed app: a packaged GUI has no console, so errors go to a log file and a dialog."""

import datetime  # time stamp of each report
import os  # environment variables that locate the per-user folder
import sys  # platform name and the exception hook
import traceback  # readable stack traces
from pathlib import Path  # file paths


def data_dir() -> Path:
    """Per-user folder where txt2md keeps its log (created on first use)."""
    override = os.environ.get('TXT2MD_DATA_DIR')  # lets tests and portable installs choose the folder
    if override:  # explicit choice wins
        folder = Path(override)  # use it as is
        folder.mkdir(parents=True, exist_ok=True)  # create it when missing
        return folder  # ready to use
    if sys.platform.startswith('win'):  # Windows
        base = Path(os.environ.get('LOCALAPPDATA') or Path.home() / 'AppData' / 'Local')  # %LOCALAPPDATA%
    elif sys.platform == 'darwin':  # macOS
        base = Path.home() / 'Library' / 'Application Support'  # standard application support folder
    else:  # Linux and others
        base = Path(os.environ.get('XDG_STATE_HOME') or Path.home() / '.local' / 'state')  # XDG state folder
    folder = base / 'txt2md'  # one folder for this app
    folder.mkdir(parents=True, exist_ok=True)  # create it when missing
    return folder  # ready to use


def log_exception(exc_type, exc, tb) -> Path:
    """Append one traceback to crash.log and return the log path (never raises)."""
    path = data_dir() / 'crash.log'  # the log file
    try:  # a failing logger must not hide the original error
        with path.open('a', encoding='utf-8') as fh:  # append mode keeps older reports
            fh.write(f'--- {datetime.datetime.now().isoformat(timespec="seconds")} ---\n')  # report header
            fh.write(''.join(traceback.format_exception(exc_type, exc, tb)) + '\n')  # full stack trace
    except OSError:  # disk full or folder not writable
        pass  # nothing more can be done
    return path  # shown to the person so they can send it


def show_error_dialog(path: Path) -> None:
    """Tell the person that something broke and where the details are (used when no window can show a toast)."""
    try:  # tkinter may itself be the problem
        import tkinter  # standard library
        from tkinter import messagebox  # native message box
        root = tkinter.Tk()  # a window is needed as the dialog's parent
        root.withdraw()  # but it must stay invisible
        messagebox.showerror('txt2md', f'txt2md hit an unexpected error.\n\nDetails were saved to:\n{path}')  # message
        root.destroy()  # clean up the helper window
    except Exception:  # nothing else can be shown
        pass  # give up silently


def install_excepthook() -> None:
    """Route uncaught exceptions of the main thread to the log file and a dialog (called once at start-up)."""
    def hook(exc_type, exc, tb) -> None:  # replaces sys.excepthook
        path = log_exception(exc_type, exc, tb)  # record it
        if not getattr(sys, 'frozen', False) and sys.__stderr__:  # running from source: also print it
            traceback.print_exception(exc_type, exc, tb)  # normal Python behaviour for developers
        show_error_dialog(path)  # and tell the person
    sys.excepthook = hook  # activate the hook
