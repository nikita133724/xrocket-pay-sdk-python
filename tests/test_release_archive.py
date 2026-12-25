from pathlib import Path
from tools.check_release_archives import inspect_archive
import zipfile


def test_allowed_wheel(tmp_path: Path):
    p = tmp_path / "example.whl"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("xrocket_pay/__init__.py", "# safe")
        z.writestr("example-0.1.dist-info/METADATA", "Metadata-Version: 2.4")
    assert inspect_archive(p) == []


def test_rejects_private_runtime_and_credentials(tmp_path: Path):
    p = tmp_path / "example.whl"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("xrocket_pay/.env", "SYNTHETIC=demo")
        z.writestr("xrocket_pay/.env2", "SYNTHETIC=demo")
        z.writestr("runtime/events.sqlite3", "")
        z.writestr("backups/test.py", "")
        z.writestr("xrocket_pay/leak.py", "token='123456:" + "A" * 35 + "'")
        z.writestr("../escaped.py", "")
    errors = inspect_archive(p)
    assert len(errors) >= 6
    assert all("AAAAAAAA" not in err for err in errors)
