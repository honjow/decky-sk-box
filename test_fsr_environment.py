import tempfile
import unittest
from pathlib import Path

from py_modules.fsr import detect_proton, session_status


class SessionTest(unittest.TestCase):
    def test_session(self):
        dll = Path("/test/current/amdxcffx64.dll")
        lite = {"PROTON_FSR4_UPGRADE": str(dll), "FSR4_MODEL": "int8_lite",
                "PROTON_FSR4_INDICATOR": "1"}
        self.assertEqual(session_status(dll, "int8_lite", True, True, [lite]), "active")
        self.assertEqual(session_status(dll, "int8_lite", True, True, [{}]), "pending")
        self.assertEqual(session_status(dll, "int8_lite", False, True, [lite]), "pending")
        self.assertEqual(session_status(dll, "auto", True, True, [lite]), "pending")
        self.assertEqual(session_status(dll, "off", False, True, [lite]), "pending")
        self.assertEqual(session_status(dll, "off", False, True, [{}]), "off")
        self.assertEqual(session_status(dll, "auto", False, True, []), "unknown")
        self.assertEqual(session_status(dll, "int8_lite", True, True, [{}, lite]), "unknown")
        self.assertEqual(session_status(dll, "auto", False, False, [{}]), "unavailable")


class EnvironmentTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.root = self.home / ".local/share/Steam/compatibilitytools.d"
        self.root.mkdir(parents=True)

    def add(self, name, lite=True, custom=True):
        tool = self.root / name
        tool.mkdir()
        (tool / "proton").touch()
        lib = tool / "files/lib/wine/x86_64-windows/amdxc64.dll"
        lib.parent.mkdir(parents=True)
        lib.write_bytes(b"FSR4_MODEL int8_lite" if lite else b"")
        script = tool / "protonfixes/upscalers.py"
        script.parent.mkdir()
        script.write_bytes(b"PROTON_FSR4_UPGRADE amdxcffx64.dll path.is_absolute()" if custom else b"")

    def scan(self):
        return detect_proton(self.home, system=())

    def test_missing(self):
        self.assertEqual([row["status"] for row in self.scan()], ["未检测到"] * 2)

    def test_minimum_and_alias(self):
        self.add("GE-Proton11-16-x86_64")
        self.add("proton-cachyos-11.0-20261203-slr")
        (self.home / ".steam").mkdir()
        (self.home / ".steam/root").symlink_to(self.root.parent)
        self.assertEqual([row["status"] for row in self.scan()], ["支持"] * 2)

    def test_old_backport_and_partial(self):
        self.add("GE-Proton11-9", lite=False)
        self.add("GE-Proton11-15")
        self.add("proton-cachyos-11.0-20261015", custom=False)
        self.add("proton-cachyos-11.0-20261203", lite=False)
        statuses = {row["version"]: row["status"] for row in self.scan()}
        self.assertEqual(statuses, {"11-9": "版本过低", "11-15": "支持",
                                    "11.0-20261015": "版本过低", "11.0-20261203": "待确认"})


if __name__ == "__main__":
    unittest.main()
