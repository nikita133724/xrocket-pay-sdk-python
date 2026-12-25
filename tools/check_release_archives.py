"""Verify package archives without extraction / Проверка архивов без распаковки."""
from __future__ import annotations

import argparse
from pathlib import Path, PurePosixPath
import re
import tarfile
import zipfile

PRIVATE = {".env", ".venv", ".test-venv", ".git", "backups", "patches", "runtime",
           ".xrocket-testnet-runs", "testnet-results", "__pycache__", ".pytest_cache"}
PRIVATE_EXT = (".log", ".sqlite", ".sqlite3", ".db", ".pem", ".key", ".pyc")
MAX_SCAN = 8 * 1024 * 1024
TOKEN_PATTERNS = [
    re.compile(rb"(?<![A-Za-z0-9])\d{6,15}:[A-Za-z0-9_-]{30,}(?![A-Za-z0-9_-])"),
    re.compile(rb"eyJ[A-Za-z0-9_-]{15,}\.[A-Za-z0-9_-]{15,}\.[A-Za-z0-9_-]{20,}"),
    re.compile(rb"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
]


def check_member(name: str, data: bytes | None, *, wheel: bool) -> list[str]:
    path = PurePosixPath(name)
    parts = path.parts
    if not parts or path.is_absolute() or ".." in parts or "\\" in name:
        return ["unsafe archive path"]
    # Allow public example only. / Разрешён только шаблон переменных.
    private = any(p in PRIVATE or (p.startswith(".env") and p != ".env.example") for p in parts)
    if private or name.lower().endswith(PRIVATE_EXT):
        return [f"private/unwanted path: {name}"]
    if wheel and not (parts[0] == "xrocket_pay" or parts[0].endswith(".dist-info")):
        return [f"unexpected wheel path: {name}"]
    if data is not None and any(p.search(data) for p in TOKEN_PATTERNS):
        # Never reproduce matched credential text. / Не печатаем совпадение.
        return [f"possible secret pattern in: {name}"]
    return []


def inspect_archive(path: Path) -> list[str]:
    errors = []
    wheel = path.suffix == ".whl"
    if wheel or path.suffix == ".zip":
        with zipfile.ZipFile(path) as archive:
            for info in archive.infolist():
                if info.is_dir():
                    continue
                invalid = check_member(info.filename, None, wheel=wheel)
                if invalid:
                    errors.extend(invalid)
                    continue
                if info.file_size > MAX_SCAN:
                    errors.append("oversized member: " + info.filename)
                    continue
                if (info.external_attr >> 16) & 0o170000 == 0o120000:
                    errors.append("symlink member: " + info.filename)
                    continue
                errors.extend(check_member(info.filename, archive.read(info), wheel=wheel))
    elif path.name.endswith(".tar.gz"):
        with tarfile.open(path, "r:gz") as archive:
            for member in archive:
                if member.isdir():
                    continue
                invalid = check_member(member.name, None, wheel=False)
                if invalid:
                    errors.extend(invalid)
                    continue
                if not member.isfile() or member.size > MAX_SCAN:
                    errors.append("unsafe or oversized member: " + member.name)
                    continue
                file = archive.extractfile(member)
                if file is None:
                    errors.append("unreadable member: " + member.name)
                    continue
                with file:
                    errors.extend(check_member(member.name, file.read(MAX_SCAN + 1), wheel=False))
    else:
        errors.append("unsupported archive")
    return errors


def main():
    parser = argparse.ArgumentParser(description="Check release archives for private paths and obvious secret patterns")
    parser.add_argument("directory", type=Path)
    ns = parser.parse_args()
    paths = sorted([*ns.directory.glob("*.whl"), *ns.directory.glob("*.tar.gz")])
    if not paths:
        print("FAIL: no package archives")
        return 1
    errors = 0
    for p in paths:
        found = inspect_archive(p)
        print(f"{p.name}: {'PASS' if not found else 'FAIL'}")
        for error in found:
            print("  " + error)
        errors += len(found)
    return int(errors > 0)


if __name__ == "__main__":
    raise SystemExit(main())
