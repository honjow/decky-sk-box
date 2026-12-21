"""User-side FSR defaults for Gamescope and systemd environment.d."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

# AMD Adrenalin 26.11.1 RDNA Windows package, Display driver.
DRIVER = "amd-software-adrenalin-edition-26.11.1-win11-c.exe"
MEMBER = "Packages/Drivers/Display/WT6A_INF/B026778/amdxcffx64.dll"
SHA256 = "95176889a16dfdc1f1dff4c3c535301065f2dc1761519a0c92fe2067edbc6218"
MODELS = ("auto", "int8_lite", "int8", "int8_rdna2", "fp8")
HEADER = "# Managed by SK Box FSR\n"


def verified(path):
    if not path.is_file() or path.stat().st_size != 84933456:
        return False
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest() == SHA256


def install(home, dll):
    downloads = home / "Downloads"
    archive = downloads / DRIVER
    source = downloads / dll.name
    dll.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=dll.parent) as temp:
        candidate = Path(temp) / dll.name
        if archive.is_file():
            result = subprocess.run(
                ["7z", "e", "-y", "-o" + temp, "--", str(archive), MEMBER],
                stdout=subprocess.DEVNULL, timeout=180,
            )
            if result.returncode:
                raise ValueError("提取失败，请检查 7z 和 AMD 26.11.1 驱动包")
        elif source.is_file():
            if not verified(source):
                raise ValueError("下载目录中的 DLL 与 AMD 26.11.1 版本不符")
            shutil.copyfile(source, candidate)
        else:
            raise ValueError(f"请将 {DRIVER} 放入 ~/Downloads")
        if not verified(candidate):
            raise ValueError("4.1.2 组件校验失败，原组件已保留")
        candidate.replace(dll)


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


def manage(home, action, model, indicator):
    dll = home / ".local/share/decky-sk-box/fsr/4.1.2/amdxcffx64.dll"
    conf = home / ".config/environment.d/80-sk-box-fsr.conf"
    previous = read_config(conf, dll)
    if action == "install":
        install(home, dll)
    ready = verified(dll)
    if action == "apply":
        if model == "off":
            conf.unlink(missing_ok=True)
        else:
            if not ready:
                raise ValueError("请先安装或修复 FSR 4.1.2 组件")
            content = config_text(dll, model, indicator)
            conf.parent.mkdir(parents=True, exist_ok=True)
            with TemporaryDirectory(dir=conf.parent) as temp:
                pending = Path(temp) / conf.name
                pending.write_text(content, encoding="utf-8")
                pending.replace(conf)
    current = read_config(conf, dll)
    return {"ready": ready, "model": current[0], "indicator": current[1],
            "changed": previous != current}


if __name__ == "__main__":
    try:
        if os.getuid() == 0:
            raise ValueError("请使用普通用户安装组件")
        result = manage(Path.home(), sys.argv[1], sys.argv[2], sys.argv[3] == "1")
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        result = {"error": str(exc)}
    print(json.dumps(result))
