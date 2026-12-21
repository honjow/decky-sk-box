# SK Box

Decky plugins for Sk-ChimeraOS.

## Installation

```bash
curl -L https://github.com/honjow/decky-sk-box/raw/main/install.sh | sh
```

## FSR 超分辨率

1. 从 [AMD 26.11.1 发布页](https://www.amd.com/en/resources/support-articles/release-notes/RN-RAD-WIN-26-11-1.html) 下载 RDNA Windows 驱动包，保留原名 `amd-software-adrenalin-edition-26.11.1-win11-c.exe`，放在 `~/Downloads`。也可以只放从该版本提取的 `amdxcffx64.dll`。两者都在时优先读取驱动包。
2. 在 SK Box → FSR 超分辨率 → 管理 FSR 4 中导入组件。驱动包由 7z 解压，校验通过后将 DLL 保存到 `~/.local/share/decky-sk-box/fsr/4.1.2/`。插件只接受已验证的这个版本。
3. 打开全局 FSR 4，选择模型，可选开启验证水印。重新登录游戏模式后，使用支持模型选择的 GE-Proton 或 Proton-CachyOS，在兼容游戏内启用 FSR。INT8 Lite 的水印应显示 `FSR4L-i8`。

单游戏启动参数优先。例如 `PROTON_FSR4_UPGRADE=1` 会覆盖这里指定的 DLL 路径。请保留原参数备份，只移除冲突变量，保留原有启动器和 `%command%`。

关闭全局开关会移除 SK Box 创建的 `~/.config/environment.d/80-sk-box-fsr.conf`，重新登录后生效。卸载插件前请先关闭开关。组件文件会保留供再次启用。
