"""User-side FSR defaults for Gamescope and systemd environment.d."""
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

MODELS = ("auto", "int8_lite", "int8", "int8_rdna2", "fp8")
HEADER = "# Managed by SK Box FSR\n"


# Only the helper subprocess (running as the desktop user) imports these modules.
sys.path.insert(0, str(Path(__file__).resolve().parent / "fsr_vendor"))
NAME = "amdxcffx64.dll"
LIMIT = 256 * 1024 * 1024
KNOWN = {
    "cc5d8da428707b12020ceb4ae7d26dbe408eb0e766fde23cb365468636d671aa",
    "95176889a16dfdc1f1dff4c3c535301065f2dc1761519a0c92fe2067edbc6218",
}


def version_of(data):
    # The Windows file version is unrelated to the upscaler version.
    values = set()
    for marker in re.finditer(rb"FSR(\d+)\0", data):
        prefix = data[max(0, marker.start() - 32):marker.start()]
        version = re.search(rb"(?<![0-9.])(\d{1,3}\.\d{1,3}\.\d{1,3})\0{1,16}$", prefix)
        if version and version[1].split(b".")[0] == marker[1]:
            values.add(version[1])
    if len(values) != 1:
        raise ValueError("无法唯一识别 FSR 版本")
    version = next(iter(values)).decode()
    numbers = tuple(map(int, version.split(".")))
    if not (4, 1, 2) <= numbers < (5, 0, 0):
        raise ValueError(f"FSR {version} 超出支持范围（4.1.2 至 4.x）")
    if b"FSR4L-i8\0" not in data or b"FSR4-i8\0" not in data:
        raise ValueError("未识别到 INT8 和 Lite 模型")
    return version


def inspect_dll(path):
    import pefile
    from signify.authenticode import AuthenticodeFile

    if path.is_symlink() or not path.is_file() or not 0 < path.stat().st_size <= LIMIT:
        raise ValueError("组件文件无效或超过 256 MiB")
    raw = path.read_bytes()
    try:
        verified = AuthenticodeFile.from_stream(io.BytesIO(raw)).verify(
            signature_types="embedded", multi_verify_mode="first",
            countersignature_mode="strict", ignore_parse_errors=False,
        )
        signature, _, chains = verified[0]
        signer = next(iter(chains))[-1].subject.asn1.native
        signed = signature.signer_info.countersigner.signing_time
        if (signer.get("organization_name") != "Advanced Micro Devices"
                or signer.get("common_name") != "Advanced Micro Devices"
                or signer.get("country_name") != "US"
                or signature.digest_algorithm().name not in ("sha256", "sha384", "sha512")
                or not signed):
            raise ValueError("unexpected publisher or timestamp")
    except Exception as exc:
        raise ValueError("AMD 签名、证书链或时间戳校验失败") from exc

    try:
        with pefile.PE(data=raw, fast_load=True) as pe:
            pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_EXPORT"]])
            exports = pe.DIRECTORY_ENTRY_EXPORT
            if (pe.FILE_HEADER.Machine != 0x8664 or not pe.is_dll()
                    or exports.name.lower() != NAME.encode()
                    or not {b"UpdateFfxApiProvider", b"UpdateFfxApiProviderEx"}.issubset(
                        symbol.name for symbol in exports.symbols)):
                raise ValueError
            data = next(s.get_data() for s in pe.sections if s.Name.rstrip(b"\0") == b".rdata")
    except Exception as exc:
        raise ValueError("组件架构、名称或 FidelityFX 接口不兼容") from exc
    version = version_of(data)
    digest = hashlib.sha256(raw).hexdigest()
    return {"id": digest, "version": version, "signed": signed.isoformat(),
            "experimental": digest not in KNOWN}


def order(item):
    return tuple(map(int, item["version"].split("."))), item["signed"]


def members(archive):
    # Discover internal paths without executing the installer.
    listing = subprocess.run(
        ["7z", "l", "-ba", "-slt", "-ir!amdxcffx64.dll", "--", str(archive)],
        check=True, stdin=subprocess.DEVNULL, capture_output=True, timeout=60,
        encoding="utf-8", errors="replace",
    ).stdout
    for name, size in re.findall(r"^Path = (.+)\nSize = (\d+)$", listing, re.M):
        if 0 < int(size) <= LIMIT and not re.search(r"(?i)(?:^|/)Display[0-9]+/", name):
            yield name


def candidates(downloads):
    if downloads.is_dir():
        for path in sorted(downloads.iterdir(), key=lambda p: (p.suffix.lower(), p.name.lower())):
            name = path.name.lower()
            if name == "amdxcffx64.dll" or (name.endswith(".exe") and "amd" in name):
                if not path.is_symlink() and path.is_file():
                    yield path


def save_build(root, path, item):
    folder = root / "versions" / item["id"]
    if folder.is_symlink() or folder.parent.is_symlink():
        raise ValueError("版本目录异常")
    folder.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=folder) as temp:
        pending = Path(temp) / NAME
        shutil.copyfile(path, pending)
        with pending.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != item["id"]:
                raise ValueError("导入期间文件已变化")
        pending.replace(folder / NAME)


def install(home, root, items):
    files = list(candidates(home / "Downloads"))
    if not files:
        raise ValueError("请将 AMD Windows 驱动包或 amdxcffx64.dll 放入 ~/Downloads")
    best = None
    error = "未发现支持的 AMD FSR 组件"
    root.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=root) as temp:
        candidate = Path(temp) / NAME
        for source in files:
            try:
                direct = source.suffix.lower() == ".dll"
                for member in ([None] if direct else members(source)):
                    if direct:
                        candidate_path = source
                    else:
                        # Never execute the driver or unpack archive paths.
                        with candidate.open("wb") as output:
                            subprocess.run(
                                ["7z", "x", "-so", "-spd", "--", str(source), member],
                                check=True, stdin=subprocess.DEVNULL, stdout=output,
                                stderr=subprocess.DEVNULL, timeout=180,
                            )
                        candidate_path = candidate
                    try:
                        item = inspect_dll(candidate_path)
                    except ValueError as exc:
                        error = str(exc)
                        continue
                    if item["id"] not in items or not (root / "versions" / item["id"] / NAME).exists():
                        save_build(root, candidate_path, item)
                        items[item["id"]] = item
                    if best is None or order(item) > order(best):
                        best = item
                        origin = source.name
            except (OSError, subprocess.SubprocessError):
                error = "请检查 7z、磁盘空间和驱动包完整性"
        if best is None:
            raise ValueError(error + "，原组件已保留")
        return best, origin


def pointer(root, name):
    link = root / name
    if link.is_symlink():
        target = str(link.readlink())
        if re.fullmatch(r"versions/[a-f0-9]{64}", target):
            return target.split("/")[1]
        raise ValueError("组件指针异常")
    if link.exists():
        raise ValueError("组件路径被占用")
    return None


def activate(root, target, current):
    with TemporaryDirectory(dir=root) as temp:
        # Replace symlinks atomically so Proton never sees a partially copied DLL.
        for name, value in (("previous", current), ("current", target)):
            if value:
                link = Path(temp) / name
                link.symlink_to("versions/" + value)
                link.replace(root / name)


def library(root):
    items = {}
    versions = root / "versions"
    if versions.is_symlink():
        raise ValueError("版本目录异常")
    if versions.is_dir():
        for folder in versions.iterdir():
            if folder.is_symlink() or not re.fullmatch("[a-f0-9]{64}", folder.name):
                continue
            try:
                item = inspect_dll(folder / NAME)
            except (OSError, ValueError):
                continue
            if item["id"] == folder.name:
                items[item["id"]] = item
    return items


def config_text(dll, model, indicator):
    if model not in MODELS or not re.fullmatch(r"[/a-zA-Z0-9_. -]+", str(dll)):
        raise ValueError("不支持的 FSR 模型或主目录路径")
    lines = [f'PROTON_FSR4_UPGRADE="{dll}"']
    if model != "auto":
        lines.append(f"FSR4_MODEL={model}")
    if indicator:
        lines.append("PROTON_FSR4_INDICATOR=1")
    return HEADER + "\n".join(lines) + "\n"


def read_config(conf, dll):
    if conf.is_symlink():
        raise ValueError("FSR 配置为符号链接，请检查 " + str(conf))
    if not conf.exists():
        return "off", False
    content = conf.read_text(encoding="utf-8")
    for model in MODELS:
        for indicator in (False, True):
            if content == config_text(dll, model, indicator):
                return model, indicator
    raise ValueError("已保留外部修改的配置，请检查 " + str(conf))


MINIMUMS = {"GE-Proton": "11-16", "Proton-CachyOS": "11.0-20261203"}


def read_probe(path, limit=1024 * 1024):
    try:
        if path.is_file():
            with path.open("rb") as stream:
                return stream.read(limit)
    except OSError:
        pass
    return b""


def proton_probe(tool):
    # Never import or launch any of the installed compatibility tools.
    manifest = read_probe(tool / "compatibilitytool.vdf").decode(errors="replace")
    display = re.search(r'(?im)^\s*"display_name"\s*"([^"]+)"', manifest)
    version = read_probe(tool / "version", 4096).decode(errors="replace")
    identity = " ".join((version, display[1] if display else "", tool.name))
    family = None
    for label, pattern in (
        ("GE-Proton", r"\bGE[-_ ]?Proton[-_ ]?(\d{1,4}-\d{1,6})?"),
        ("Proton-CachyOS", r"\b(?:Proton[-_ ]?)?CachyOS[-_ ]?(\d{1,4}\.\d{1,3}-\d{8})?"),
    ):
        matches = re.findall(pattern, identity, re.I)
        if matches:
            family = label
            version = next(filter(None, matches), "")
            break
    if not family:
        if "proton" not in identity.lower() or not (tool / "proton").is_file():
            return None
        family = re.sub(r"-(?:x86_64|amd64)$", "", (display[1] if display else tool.name)[:80], flags=re.I)
        version = ""

    def parts(value):
        return tuple(map(int, re.findall(r"\d+", value)))

    minimum = MINIMUMS.get(family)
    low = bool(minimum and version and parts(version) < parts(minimum))
    lite = False
    for lib in ("lib", "lib64"):
        binary = read_probe(tool / f"files/{lib}/wine/x86_64-windows/amdxc64.dll", 16 << 20)
        if b"FSR4_MODEL" in binary and b"int8_lite" in binary:
            lite = True
            break
    script = read_probe(tool / "protonfixes/upscalers.py")
    custom = (b"PROTON_FSR4_UPGRADE" in script and b"amdxcffx64.dll" in script
              and (b".is_absolute(" in script or b".isabs(" in script))
    supported = lite and custom and (tool / "proton").is_file()
    status = "支持" if supported else ("版本过低" if low else "待确认")
    return {"name": family, "version": version, "status": status,
            "supported": supported}


def proton_dirs(home, system):
    roots = (home / ".steam/root", home / ".steam/steam", home / ".local/share/Steam",
             home / ".var/app/com.valvesoftware.Steam/data/Steam", *system)
    seen = set()
    for root in roots:
        try:
            tools = sorted((root / "compatibilitytools.d").iterdir())
        except OSError:
            continue
        for tool in tools:
            try:
                if not tool.is_dir() or tool.resolve() in seen:
                    continue
                seen.add(tool.resolve())
                yield tool
            except (OSError, RuntimeError):
                continue


def detect_proton(home, system=(Path("/usr/share/steam"), Path("/usr/local/share/steam"))):
    rows = [row for tool in proton_dirs(home, system) if (row := proton_probe(tool))]
    for name in MINIMUMS:
        if not any(row["name"] == name for row in rows):
            rows.append({"name": name, "version": "", "status": "未检测到",
                         "supported": False})
    return sorted(rows, key=lambda row: (row["name"] not in MINIMUMS, row["name"],
                                         not row["supported"], row["version"]))


# The Proton session already contains Steam's environment at this point.
# Generate only fixed variants so we can recognize our files byte for byte.
LAUNCH_SETTINGS = b'''# Managed by SK Box FSR (game launch)
import __main__
from pathlib import Path

user_settings = {}
baseline = (@MODEL@, @INDICATOR@)


def _sk_box_fsr():
    env = getattr(getattr(__main__, "g_session", None), "env", None)
    if not isinstance(env, dict):
        return
    home = Path.home()
    root = home / ".local/share/decky-sk-box/fsr"
    dll = root / "current/amdxcffx64.dll"
    conf = home / ".config/environment.d/80-sk-box-fsr.conf"
    if conf.is_symlink():
        return
    upgrade = "PROTON_FSR4_UPGRADE"
    model, indicator = "FSR4_MODEL", "PROTON_FSR4_INDICATOR"
    owned = env.get(upgrade) in (str(dll), str(root / "4.1.2/amdxcffx64.dll"))
    if upgrade in env and not owned:
        return
    if not conf.exists():
        if owned:
            env.pop(upgrade, None)
            for key, old in zip((model, indicator), baseline):
                if env.get(key) == old:
                    env.pop(key, None)
        return
    if not conf.is_file() or conf.stat().st_size > 4096 or not dll.is_file():
        return
    lines = conf.read_text(encoding="utf-8").splitlines()
    if lines[:2] != ["# Managed by SK Box FSR", f'PROTON_FSR4_UPGRADE="{dll}"']:
        return
    values = {}
    for line in lines[2:]:
        key, _, value = line.partition("=")
        if key in values or not (
                (key == model and value in ("int8_lite", "int8", "int8_rdna2", "fp8"))
                or (key == indicator and value == "1")):
            return
        values[key] = value
    env[upgrade] = str(dll)
    for key, old in zip((model, indicator), baseline):
        if key in env and (not owned or env[key] != old):
            continue
        if key == model and "PROTON_FSR4_MODEL" in env:
            env.pop(model, None)
        elif key in values:
            env[key] = values[key]
        else:
            env.pop(key, None)


try:
    _sk_box_fsr()
except (OSError, UnicodeError):
    pass
'''


def launch_settings(model, indicator):
    if model not in (*MODELS[1:], None) or indicator not in ("1", None):
        return None
    return (LAUNCH_SETTINGS.replace(b"@MODEL@", repr(model).encode())
            .replace(b"@INDICATOR@", repr(indicator).encode()))


MANAGED_LAUNCHERS = {launch_settings(model, flag)
                     for model in (*MODELS[1:], None) for flag in ("1", None)}
OLD_WATERMARK_SHA = "3c25236c3330d0fef6abc51bd0d70c707d3bfa55e2a5e3443d832f0ce6bfdbba"


def launch_tools(home):
    for tool in proton_dirs(home, ()):
        try:
            if not tool.resolve().is_relative_to(home.resolve()) or tool.stat().st_uid != os.getuid():
                continue
            if not re.match(r"(?i)(GE-Proton|proton-cachyos)", tool.name):
                continue
            yield tool
        except (RuntimeError, OSError):
            continue


def managed_settings(path):
    if path.is_symlink():
        return None
    data = read_probe(path, 8192)
    if data in MANAGED_LAUNCHERS or hashlib.sha256(data).hexdigest() == OLD_WATERMARK_SHA:
        return data
    return None


def sync_launchers(home, payload):
    for tool in launch_tools(home):
        path = tool / "user_settings.py"
        try:
            existing = managed_settings(path)
            if existing and existing != payload and managed_settings(path) == existing:
                path.unlink()
            if not payload or path.exists() or path.is_symlink():
                continue
            row = proton_probe(tool)
            script = read_probe(tool / "proton")
            if not row or not row["supported"] or not all(marker in script for marker in (
                    b"import user_settings", b"g_session = Session()", b"PROTON_FSR4_INDICATOR",
                    b"FSR_WATERMARK", b"fsr4hud", b"PROTON_FSR4_UPGRADE")):
                continue
            # Publish without overwriting a settings file created concurrently.
            with TemporaryDirectory(dir=tool) as temp:
                source = Path(temp) / path.name
                source.write_bytes(payload)
                os.link(source, path)
        except OSError:
            continue


def steam_environments(proc=Path("/proc")):
    """Read only FSR settings from this user's Steam client processes."""
    keys = {b"PROTON_FSR4_UPGRADE", b"FSR4_MODEL", b"PROTON_FSR4_INDICATOR"}
    for pid in proc.glob("[0-9]*"):
        try:
            if (pid / "comm").read_bytes().strip() != b"steam" or pid.stat().st_uid != os.getuid():
                continue
            if (pid / "exe").readlink().name != "steam":
                continue
            data = (pid / "environ").read_bytes()
            if data:
                yield {os.fsdecode(k): os.fsdecode(v) for field in data.split(b"\0")
                       for k, sep, v in [field.partition(b"=")] if sep and k in keys}
        except OSError:
            continue


def session_status(dll, model, indicator, ready, environments):
    expected = {}
    if model != "off":
        if not ready:
            return "unavailable"
        expected["PROTON_FSR4_UPGRADE"] = str(dll)
        if model != "auto":
            expected["FSR4_MODEL"] = model
        if indicator:
            expected["PROTON_FSR4_INDICATOR"] = "1"
    matches = {env == expected for env in environments}
    if len(matches) != 1:
        return "unknown"
    if False in matches:
        return "pending"
    return "active" if expected else "off"


def runtime_status(home, dll, desired, ready, update=False):
    envs = list(steam_environments())
    status = session_status(dll, *desired, ready, envs)
    payload = None
    if status == "pending" and envs and all(env == envs[0] for env in envs):
        steam = envs[0]
        base = home / ".local/share/decky-sk-box/fsr"
        owned = (str(base / "current" / NAME), str(base / "4.1.2" / NAME))
        if not steam or steam.get("PROTON_FSR4_UPGRADE") in owned:
            payload = launch_settings(steam.get("FSR4_MODEL"), steam.get("PROTON_FSR4_INDICATOR"))
    if update:
        sync_launchers(home, payload)
    if payload:
        names = [tool.name for tool in launch_tools(home)
                 if managed_settings(tool / "user_settings.py") == payload]
        if names:
            return "game", names
    return status, []


def manage(home, action, model, indicator):
    root = home / ".local/share/decky-sk-box/fsr"
    legacy = root / "4.1.2" / NAME
    dll = root / "current" / NAME
    conf = home / ".config/environment.d/80-sk-box-fsr.conf"
    current = pointer(root, "current")
    prior = pointer(root, "previous")
    try:
        original = read_config(conf, dll)
        migrate = False
    except ValueError:
        original = read_config(conf, legacy)
        migrate = True
    if action == "session":
        configured = legacy if migrate or not current else dll
        session, tools = runtime_status(home, configured, original, configured.is_file())
        return {"session": session, "launchTools": tools,
                "model": original[0], "indicator": original[1], "current": current}
    items = library(root)
    if not current and legacy.is_file():
        try:
            old = inspect_dll(legacy)
        except ValueError:
            old = None
        if old and not old["experimental"]:
            items[old["id"]] = old
            current = old["id"]
            if action != "status":
                save_build(root, legacy, old)

    source = None
    imported = None
    target = current
    if action == "install":
        imported, source = install(home, root, items)
        if not imported["experimental"] and (
                current not in items or order(imported) > order(items[current])):
            target = imported["id"]
    elif action in ("select", "rollback"):
        target = prior if action == "rollback" else model
        if target not in items:
            raise ValueError("目标版本不存在或校验失败，已保留原组件")

    if action != "status" and target in items and target != pointer(root, "current"):
        if current in items and target != current:
            prior = current
        activate(root, target, prior)
    ready = target in items
    desired = (model, indicator) if action == "apply" else original
    if action != "status":
        if desired[0] == "off":
            if action == "apply":
                conf.unlink(missing_ok=True)
        else:
            if not ready:
                raise ValueError("请先安装或修复 FSR 组件")
            content = config_text(dll, *desired)
            if not conf.exists() or conf.read_text(encoding="utf-8") != content:
                conf.parent.mkdir(parents=True, exist_ok=True)
                with TemporaryDirectory(dir=conf.parent) as temp:
                    pending = Path(temp) / conf.name
                    pending.write_text(content, encoding="utf-8")
                    pending.replace(conf)
    configured = legacy if migrate and action == "status" else dll
    session, tools = runtime_status(home, configured, desired, ready, action == "apply")
    return {"session": session, "launchTools": tools, "current": pointer(root, "current"),
            "ready": ready, "active": items.get(target), "proton": detect_proton(home),
            "previous": items.get(prior) if prior != target else None,
            "versions": sorted(items.values(), key=order, reverse=True),
            "source": source, "imported": imported, "model": desired[0],
            "indicator": desired[1], "changed": desired != original or (migrate and action != "status")}


if __name__ == "__main__":
    try:
        if os.getuid() == 0:
            raise ValueError("请使用普通用户安装组件")
        result = manage(Path.home(), sys.argv[1], sys.argv[2], sys.argv[3] == "1")
    except ImportError:
        result = {"error": "缺少签名验证依赖，请重新安装 SK Box"}
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        result = {"error": str(exc)}
    print(json.dumps(result))
