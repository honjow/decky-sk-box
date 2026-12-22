import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace
from pathlib import Path

from py_modules.fsr import (launch_settings, detect_proton,
                            runtime_status, session_status)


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

    @patch("py_modules.fsr.os.getuid", return_value=Path.home().stat().st_uid, create=True)
    def test_watermark_launch(self, _uid):
        self.add("GE-Proton11-19")
        tool = self.root / "GE-Proton11-19"
        (tool / "proton").write_text("import user_settings; g_session = Session()\n"
                                     "PROTON_FSR4_INDICATOR FSR_WATERMARK fsr4hud PROTON_FSR4_UPGRADE")
        path = tool / "user_settings.py"
        dll = self.home / ".local/share/decky-sk-box/fsr/current/amdxcffx64.dll"
        conf = self.home / ".config/environment.d/80-sk-box-fsr.conf"
        dll.parent.mkdir(parents=True)
        dll.touch()
        conf.parent.mkdir(parents=True)
        for enable in [True, False]:
            desired = ("int8_lite", enable)
            conf.write_text(f'# Managed by SK Box FSR\nPROTON_FSR4_UPGRADE="{dll}"\n'
                            'FSR4_MODEL=int8_lite\n' +
                            ('PROTON_FSR4_INDICATOR=1\n' if enable else ''), encoding="utf-8")
            env = {"PROTON_FSR4_UPGRADE": str(dll), "FSR4_MODEL": "int8_lite"}
            if not enable:
                env["PROTON_FSR4_INDICATOR"] = "1"
            with patch("py_modules.fsr.steam_environments", return_value=[env]):
                self.assertEqual(runtime_status(self.home, dll, desired, True, True)[0], "game")
            self.assertEqual(path.read_bytes(), launch_settings("int8_lite", env.get("PROTON_FSR4_INDICATOR")))
            with patch("pathlib.Path.home", return_value=self.home), patch(
                    "__main__.g_session", SimpleNamespace(env=env), create=True):
                exec(path.read_bytes(), {})
            self.assertEqual(env.get("PROTON_FSR4_INDICATOR"), "1" if enable else None)
            with patch("py_modules.fsr.steam_environments", return_value=[{}]):
                runtime_status(self.home, dll, ("off", False), True, True)
            self.assertFalse(path.exists())
        path.write_text("# existing user file")
        env = {"PROTON_FSR4_UPGRADE": str(dll), "FSR4_MODEL": "int8_lite"}
        with patch("py_modules.fsr.steam_environments", return_value=[env]):
            self.assertEqual(runtime_status(self.home, dll, ("int8_lite", True), True, True)[0], "pending")
        self.assertEqual(path.read_text(), "# existing user file")

    def test_launch_matrix(self):
        dll = self.home / ".local/share/decky-sk-box/fsr/current/amdxcffx64.dll"
        dll.parent.mkdir(parents=True)
        dll.touch()
        conf = self.home / ".config/environment.d/80-sk-box-fsr.conf"
        conf.parent.mkdir(parents=True)
        upgrade, model, indicator = "PROTON_FSR4_UPGRADE", "FSR4_MODEL", "PROTON_FSR4_INDICATOR"

        def run(base, extra=None):
            env = {**base, **(extra or {})}
            with patch("pathlib.Path.home", return_value=self.home), patch(
                    "__main__.g_session", SimpleNamespace(env=env), create=True):
                exec(launch_settings(base.get(model), base.get(indicator)), {})
            return env

        for base in ({}, {upgrade: str(dll)}, {upgrade: str(dll), model: "int8_lite", indicator: "1"}):
            for choice in ("auto", "int8", "int8_lite", "int8_rdna2", "fp8"):
                for show in (True, False):
                    wanted = {upgrade: str(dll)}
                    lines = ["# Managed by SK Box FSR", f'{upgrade}="{dll}"']
                    if choice != "auto":
                        lines.append(f"{model}={choice}")
                        wanted[model] = choice
                    if show:
                        lines.append(f"{indicator}=1")
                        wanted[indicator] = "1"
                    conf.write_text("\n".join(lines) + "\n", encoding="utf-8")
                    self.assertEqual(run(base), wanted)
                    self.assertEqual(run(base, {upgrade: "0"})[upgrade], "0")
                    self.assertEqual(run(base, {upgrade: "1"})[upgrade], "1")
                    self.assertEqual(run(base, {model: "fp8"})[model], "fp8")
                    self.assertEqual(run(base, {indicator: "0"})[indicator], "0")
                    self.assertNotIn(model, run(base, {"PROTON_FSR4_MODEL": "int8"}))
            conf.unlink()
            self.assertEqual(run(base), {})
            self.assertEqual(run(base, {"FSR4_UPGRADE": "1"}), {"FSR4_UPGRADE": "1"})
            conf.write_text("# external configuration")
            self.assertEqual(run(base), base)

    def test_missing(self):
        self.assertEqual([row["status"] for row in self.scan()], ["未检测到"] * 2)

    @patch("py_modules.fsr.os.getuid", return_value=Path.home().stat().st_uid, create=True)
    def test_session_transitions(self, _uid):
        self.add("GE-Proton11-19")
        tool = self.root / "GE-Proton11-19"
        (tool / "proton").write_text("import user_settings; g_session = Session()\n"
                                     "PROTON_FSR4_INDICATOR FSR_WATERMARK fsr4hud PROTON_FSR4_UPGRADE")
        path = tool / "user_settings.py"
        dll = self.home / ".local/share/decky-sk-box/fsr/current/amdxcffx64.dll"
        on = {"PROTON_FSR4_UPGRADE": str(dll), "FSR4_MODEL": "int8_lite"}

        def check(envs, choice):
            with patch("py_modules.fsr.steam_environments", return_value=envs):
                return runtime_status(self.home, dll, (choice, False), True, True)[0]

        self.assertEqual(check([{}], "auto"), "game")
        self.assertEqual(path.read_bytes(), launch_settings(None, None))
        self.assertEqual(check([{}], "off"), "off")
        self.assertFalse(path.exists())
        self.assertEqual(check([on], "off"), "game")
        self.assertEqual(path.read_bytes(), launch_settings("int8_lite", None))
        self.assertEqual(check([on], "int8"), "game")
        self.assertEqual(check([on], "int8_lite"), "active")
        self.assertFalse(path.exists())
        self.assertEqual(check([on, {}], "auto"), "pending")
        self.assertEqual(check([], "auto"), "unknown")
        self.assertEqual(check([{"PROTON_FSR4_UPGRADE": "1"}], "auto"), "pending")
        self.assertFalse(path.exists())
        existing = self.home / "my-settings.py"
        existing.write_text("# custom settings")
        path.symlink_to(existing)
        self.assertEqual(check([on], "off"), "pending")
        self.assertTrue(path.is_symlink())
        self.assertEqual(existing.read_text(), "# custom settings")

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
