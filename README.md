# SK Box

Decky plugins for Sk-ChimeraOS.

## Installation

```bash
curl -L https://github.com/honjow/decky-sk-box/raw/main/install.sh | sh
```

## FSR 超分辨率

1. 将 AMD Windows RDNA 驱动包（文件名含 AMD 的 .exe）或单独的 `amdxcffx64.dll` 放入 `~/Downloads`。可从 [AMD 26.12.1 发布页](https://www.amd.com/en/resources/support-articles/release-notes/RN-RAD-WIN-26-12-1.html) 下载示例驱动包。
2. 打开 SK Box → FSR 超分辨率 → 管理 FSR 4 → 导入或更新。使用 7z 查找主显示驱动中的 DLL。支持 4.1.2 起的 4.x 组件，单文件上限 256 MiB。导入时离线验证嵌入式 Authenticode 签名、签名时间和 AMD 发布者，检查 x64 导出接口及只读数据中的 FSR 版本、INT8 与 Lite 标记。离线校验不提供实时吊销状态。若后续 AMD 更换签名主体、数据布局或接口，可能需要更新识别规则。
3. 在“组件版本”中按版本、签名日期及 SHA-256 前八位区分构建。已知构建可自动升级，未登记的签名构建标为实验性，需手动选择。切换后可一键回退到上一次选择，重启游戏生效。损坏的版本不能切换。版本库在 `~/.local/share/decky-sk-box/fsr/versions/`，保留原 4.1.2 文件，首次迁移已开启的全局设置后需重新登录。
4. 打开全局 FSR 4，选择模型，可选开启验证水印。修改后，使用菜单列出的兼容 Proton 版本退出并重新启动游戏。仅当显示“等待重启”时，才需要重新登录游戏模式或重启掌机。使用 GE-Proton 11-16 或 Proton-CachyOS 11.0-20261203 及以上版本，在兼容游戏内启用 FSR。INT8 Lite 的水印应显示 `FSR4L-i8`。

“已生效（Steam）”表示 Steam 进程已加载所选的全局参数，游戏实际模型仍需用水印确认。完整重启游戏模式会话也可加载设置。暂时隐藏快捷菜单后，重新打开 SK Box 可继续设置。点击“返回 SK Box”退出 FSR 子页。

全局开关、超分辨率模型和验证水印均可在下一次启动游戏时应用。选择“自动”会清除 SK Box 指定的模型，关闭全局开关会撤销 SK Box 的升级请求。单游戏的独立升级请求仍可能生效。已运行的游戏不会被修改。

若 Steam 仍带有旧设置，插件按需在用户目录中兼容的 GE-Proton 或 Proton-CachyOS 下创建 `user_settings.py`。启动时只处理 SK Box 的配置，并尽量保留能与 Steam 继承值区分的单游戏参数。已有用户文件或符号链接会被跳过。恢复到 Steam 当前设置时，插件会移除自身管理的启动文件。关闭全局开关时若 Steam 仍携带旧的组件路径，启动文件会暂时保留以清除该路径。重新登录后，若要卸载插件，请在卸载前确认已关闭全局开关并清理插件管理的启动文件。

展开菜单时自动检查已安装的兼容层，也可手动刷新。检测依据为版本、模型选择和自定义 DLL 支持特征，实际生效以游戏水印为准。

单游戏启动参数优先。例如 `PROTON_FSR4_UPGRADE=1` 会覆盖这里指定的 DLL 路径。请保留原参数备份，只移除冲突变量，保留原有启动器和 `%command%`。

签名和接口校验不能保证游戏兼容性。模型支持取决于硬件、驱动、Proton 和游戏。Radeon 780M 使用 GE-Proton 11-19 运行《对马岛》时，自动选择为 INT8，指定 FP8 会回退到 FSR 3。建议这类掌机选择 INT8 Lite。插件不启用 FP8 模拟。

开发构建时执行 `python -m pip install --only-binary=:all: --require-hashes --no-compile --target py_modules/fsr_vendor -r fsr-requirements.txt`。发布流程自动打包校验依赖。使用 `python test_fsr.py <旧版4.1.2-DLL> <26.12.1-RDNA驱动包> <未登记的AMD签名4.1.2-DLL> <4.1.1-DLL>` 在临时目录回归测试。

关闭全局开关会移除 SK Box 创建的 `~/.config/environment.d/80-sk-box-fsr.conf`。卸载插件前请先关闭开关。组件文件会保留供再次启用。
