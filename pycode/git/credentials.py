"""GitHub token storage and Git authentication.

The token is kept in the operating system's keychain (Windows Credential Manager,
macOS Keychain, GNOME Keyring / KWallet on Linux) through the `keyring` package.
If no keychain is available, Py Design Studio can keep it in a file readable only by you.

Git gets the token through GIT_ASKPASS: a tiny script that answers Git's
username/password questions from an environment variable that only Py Design Studio's own
git commands receive, so the token never appears in a command line or on disk
in the script.
"""
import os
import stat
import sys

from PySide6.QtCore import QStandardPaths

SERVICE = "Py Design Studio - GitHub"
OLD_SERVICE = "PyCode-GitHub"          # before the rename (1.0.0): read once, then copied over
ACCOUNT = "token"
IS_WINDOWS = sys.platform.startswith("win")


def _data_dir() -> str:
    folder = QStandardPaths.writableLocation(QStandardPaths.AppDataLocation)
    os.makedirs(folder, exist_ok=True)
    return folder


def _token_file() -> str:
    return os.path.join(_data_dir(), "github_token")


def _keyring():
    try:
        import keyring
        backend = keyring.get_keyring()
        if "fail" in type(backend).__module__ or "null" in type(backend).__module__.lower():
            return None
        return keyring
    except Exception:
        return None


def keychain_available() -> bool:
    kr = _keyring()
    if not kr:
        return False
    try:
        kr.get_password(SERVICE, "__probe__")
        return True
    except Exception:
        return False


def save_token(token: str, allow_file: bool = False) -> str:
    """Store the token. Returns 'keychain' or 'file'. Raises RuntimeError if neither is allowed."""
    kr = _keyring()
    if kr:
        try:
            kr.set_password(SERVICE, ACCOUNT, token)
            _delete_file()
            return "keychain"
        except Exception:
            pass
    if not allow_file:
        raise RuntimeError("No system keychain is available.")
    path = _token_file()
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(token)
    if not IS_WINDOWS:
        os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)
    return "file"


def load_token() -> str:
    kr = _keyring()
    if kr:
        try:
            token = kr.get_password(SERVICE, ACCOUNT)
            if token:
                return token
            token = _move_old_secret(kr, OLD_SERVICE, SERVICE, ACCOUNT)
            if token:
                return token
        except Exception:
            pass
    try:
        with open(_token_file(), encoding="utf-8") as fh:
            return fh.read().strip()
    except OSError:
        return ""


def _move_old_secret(kr, old_service: str, new_service: str, name: str) -> str:
    """A token or key saved by PyCode 1.0.0 (under its old keychain name): copy it to the new name, remove
    the old entry, and return it. "" if there was none."""
    try:
        value = kr.get_password(old_service, name)
    except Exception:
        return ""
    if not value:
        return ""
    try:
        kr.set_password(new_service, name, value)
        kr.delete_password(old_service, name)
    except Exception:
        pass
    return value


def _delete_file():
    try:
        os.remove(_token_file())
    except OSError:
        pass


def delete_token():
    kr = _keyring()
    if kr:
        try:
            kr.delete_password(SERVICE, ACCOUNT)
        except Exception:
            pass
        try:
            kr.delete_password(OLD_SERVICE, ACCOUNT)
        except Exception:
            pass
    _delete_file()


def askpass_script() -> str:
    """Create (once) and return the path of the GIT_ASKPASS helper."""
    folder = _data_dir()
    if IS_WINDOWS:
        path = os.path.join(folder, "py-design-studio-askpass.cmd")
        content = ("@echo off\r\n"
                   "echo %~1 | findstr /i \"username\" >nul && (echo x-access-token& exit /b 0)\r\n"
                   "echo %PYCODE_GIT_TOKEN%\r\n")
    else:
        path = os.path.join(folder, "py-design-studio-askpass.sh")
        content = ("#!/bin/sh\n"
                   "case \"$1\" in\n"
                   "  *sername*) echo x-access-token ;;\n"
                   "  *) echo \"$PYCODE_GIT_TOKEN\" ;;\n"
                   "esac\n")
    try:
        with open(path, encoding="utf-8") as fh:
            current = fh.read()
    except OSError:
        current = None
    if current != content:
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(content)
        if not IS_WINDOWS:
            os.chmod(path, 0o700)
    return path


def git_env(token: str) -> dict:
    """Extra environment for git commands so HTTPS pushes to GitHub use the token."""
    env = {"GIT_TERMINAL_PROMPT": "0"}
    if token:
        env["GIT_ASKPASS"] = askpass_script()
        env["PYCODE_GIT_TOKEN"] = token
    return env


# ---- other secrets (Phase 10: AI provider API keys) -------------------------------------------
SECRETS_SERVICE = "Py Design Studio"
OLD_SECRETS_SERVICE = "PyCode"


def _secret_file(name: str) -> str:
    folder = os.path.join(_data_dir(), "secrets")
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, "".join(c for c in name if c.isalnum() or c in "-_"))


def save_secret(name: str, value: str) -> str:
    """Store a secret in the system keychain, or a private file if there's no keychain.
    Returns 'keychain' or 'file'."""
    kr = _keyring()
    if kr:
        try:
            kr.set_password(SECRETS_SERVICE, name, value)
            try:
                os.remove(_secret_file(name))
            except OSError:
                pass
            return "keychain"
        except Exception:
            pass
    path = _secret_file(name)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(value)
    if not IS_WINDOWS:
        os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)
    return "file"


def load_secret(name: str) -> str:
    kr = _keyring()
    if kr:
        try:
            value = kr.get_password(SECRETS_SERVICE, name)
            if value:
                return value
            value = _move_old_secret(kr, OLD_SECRETS_SERVICE, SECRETS_SERVICE, name)
            if value:
                return value
        except Exception:
            pass
    try:
        with open(_secret_file(name), encoding="utf-8") as fh:
            return fh.read().strip()
    except OSError:
        return ""


def delete_secret(name: str):
    kr = _keyring()
    if kr:
        try:
            kr.delete_password(SECRETS_SERVICE, name)
        except Exception:
            pass
        try:
            kr.delete_password(OLD_SECRETS_SERVICE, name)
        except Exception:
            pass
    try:
        os.remove(_secret_file(name))
    except OSError:
        pass
