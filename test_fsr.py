"""Run with Python 3.11+, bundled verification dependencies and local AMD samples."""
from pathlib import Path
import shutil
import sys
import tempfile

from py_modules import fsr


def rejects(call, reason):
    try:
        call()
    except ValueError as exc:
        assert reason in str(exc), str(exc)
        print("Rejected:", exc, flush=True)
    else:
        raise AssertionError(reason)


def run(older, package, experimental, unsupported):
    markers = b"\0\0FSR4\0FSR4-i8\0FSR4L-i8\0"
    assert fsr.version_of(b"4.10.3" + markers) == "4.10.3"
    rejects(lambda: fsr.version_of(b"5.0.0\0FSR5\0"), "超出")
    rejects(lambda: fsr.version_of(b"4.2.0" + markers + b"4.2.1" + markers), "唯一")
    with tempfile.TemporaryDirectory() as temp:
        home = Path(temp)
        downloads = home / "Downloads"
        downloads.mkdir()
        raw = downloads / fsr.NAME
        root = home / ".local/share/decky-sk-box/fsr"
        conf = home / ".config/environment.d/80-sk-box-fsr.conf"

        def manage(action, model="off", indicator=False):
            return fsr.manage(home, action, model, indicator)

        raw.symlink_to(older.resolve())
        rejects(lambda: manage("install"), "Downloads")
        raw.unlink()
        shutil.copyfile(unsupported, raw)
        rejects(lambda: manage("install"), "4.1.1")
        shutil.copyfile(older, raw)
        with raw.open("r+b") as stream:
            stream.seek(8192)
            stream.write(b"test")
        rejects(lambda: manage("install"), "签名")
        shutil.copyfile(older, raw)
        old = manage("install")["active"]
        assert old["id"].startswith("95176889")
        assert manage("apply", "int8_lite", True)["changed"]
        before = conf.read_bytes()
        print("Signed standalone DLL OK", flush=True)
        archive = downloads / package.name
        shutil.copyfile(package, archive)
        result = manage("install")
        new = result["active"]
        assert new["id"].startswith("cc5d8da4") and result["previous"] == old
        assert result["source"] == package.name
        archive.unlink()
        assert manage("install")["active"] == new
        print("Archive and downgrade protection OK", flush=True)
        shutil.copyfile(experimental, raw)
        result = manage("install")
        extra = result["imported"]
        assert result["active"] == new and extra["experimental"]
        assert manage("select", extra["id"])["active"] == extra
        assert manage("rollback")["active"] == new
        assert conf.read_bytes() == before
        rejects(lambda: manage("select", "../bad"), "目标")
        print("Experimental, selection and rollback OK", flush=True)
        (root / "versions" / extra["id"] / fsr.NAME).write_bytes(b"broken")
        rejects(lambda: manage("rollback"), "目标")
        assert manage("status")["active"] == new
        assert manage("apply")["changed"] and not conf.exists()
        conf.write_text("# user configuration\n")
        rejects(lambda: manage("install"), "外部修改")
        assert conf.read_text() == "# user configuration\n"
        print("PASS", flush=True)


if __name__ == "__main__":
    run(*map(Path, sys.argv[1:]))
