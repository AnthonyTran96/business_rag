"""Isolate optional Windows Word conversion in a short-lived worker."""

import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from business_rag.config import NormalizationConfig
from business_rag.normalization import NormalizationError

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def convert_legacy_word(content: bytes, config: NormalizationConfig) -> bytes:
    if not config.word_conversion or sys.platform != "win32":
        raise NormalizationError("word_converter_unavailable")
    with TemporaryDirectory(prefix="business-rag-word-") as directory:
        work = Path(directory)
        (work / "input.doc").write_bytes(content)
        try:
            result = subprocess.run(
                [sys.executable, "-B", "-m", "business_rag.word_conversion", str(work)],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                timeout=config.word_timeout_seconds, creationflags=CREATE_NO_WINDOW,
            )
        except subprocess.TimeoutExpired:
            _stop_owned_word(work)
            raise NormalizationError("word_conversion_timeout") from None
        except OSError:
            raise NormalizationError("word_converter_unavailable") from None
        if result.returncode == 3:
            raise NormalizationError("word_converter_unavailable")
        if result.returncode != 0:
            raise NormalizationError("word_conversion_failed")
        try:
            return (work / "output.docx").read_bytes()
        except OSError:
            raise NormalizationError("word_conversion_failed") from None


def _stop_owned_word(work: Path) -> None:
    import pywintypes
    import win32api
    import win32con
    import win32event
    import win32process

    try:
        pid, started = (work / "word-process").read_text(encoding="ascii").splitlines()
        process = win32api.OpenProcess(
            win32con.PROCESS_QUERY_INFORMATION | win32con.PROCESS_TERMINATE | win32con.SYNCHRONIZE, False, int(pid)
        )
        try:
            creation = win32process.GetProcessTimes(process)["CreationTime"].isoformat()
            if creation == started:
                win32api.TerminateProcess(process, 1)
                win32event.WaitForSingleObject(process, 3000)
        finally:
            process.Close()
    except (OSError, ValueError, pywintypes.error):
        return


def _convert(work: Path) -> int:
    import pywintypes
    import win32api
    import win32con
    import win32process
    from win32com.client import DispatchEx

    existing = set(win32process.EnumProcesses())
    try:
        word = DispatchEx("Word.Application")
        probe = word.Documents.Add(Visible=False)
        _, pid = win32process.GetWindowThreadProcessId(probe.Windows(1).Hwnd)
        if pid in existing:
            probe.Close(SaveChanges=False)
            return 3
        process = win32api.OpenProcess(win32con.PROCESS_QUERY_INFORMATION, False, pid)
        try:
            creation = win32process.GetProcessTimes(process)["CreationTime"].isoformat()
        finally:
            process.Close()
        (work / "word-process").write_text(f"{pid}\n{creation}\n", encoding="ascii")
    except (AttributeError, OSError, pywintypes.com_error):
        return 3
    document = None
    update_links = None
    try:
        word.Visible = False
        word.DisplayAlerts = 0
        word.AutomationSecurity = 3
        update_links = word.Options.UpdateLinksAtOpen
        word.Options.UpdateLinksAtOpen = False
        document = word.Documents.Open(
            str(work / "input.doc"), ConfirmConversions=False, ReadOnly=True,
            AddToRecentFiles=False, PasswordDocument="__no_password__",
            WritePasswordDocument="__no_password__", Visible=False, NoEncodingDialog=True,
        )
        document.SaveAs2(str(work / "output.docx"), FileFormat=12, AddToRecentFiles=False)
        return 0
    except (AttributeError, pywintypes.com_error):
        return 2
    finally:
        try:
            if document is not None:
                document.Close(SaveChanges=False)
        finally:
            if update_links is not None:
                word.Options.UpdateLinksAtOpen = update_links
            # Closing the document collection with Quit also closes the blank probe.
            word.Quit(SaveChanges=False)


def word_version() -> str:
    if sys.platform != "win32":
        return "unavailable"
    import winreg
    import win32api

    location = r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\WINWORD.EXE"
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(hive, location) as key:
                binary = winreg.QueryValue(key, None)
            info = win32api.GetFileVersionInfo(binary, "\\")
        except OSError:
            continue
        return ".".join(str(value) for value in (
            win32api.HIWORD(info["FileVersionMS"]), win32api.LOWORD(info["FileVersionMS"]),
            win32api.HIWORD(info["FileVersionLS"]), win32api.LOWORD(info["FileVersionLS"]),
        ))
    return "unknown"


if __name__ == "__main__":
    raise SystemExit(_convert(Path(sys.argv[1]).resolve()))
