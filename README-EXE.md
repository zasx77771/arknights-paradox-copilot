# arknights-paradox-copilot（Windows exe 使用说明）

本目录是打包好的可执行版本。程序会自动识别并「点一个打一个」通关干员**悖论模拟**。

## 依赖（必须自备）
1. **MAA (MaaAssistantArknights)**：提供 `MaaCore.dll` 与 `resource/`（本程序只调用，不修改）。
   核心版本需 ≥ v6.23.3（目录名如 `MAA-v4.10.5` 不代表核心版本）。
2. **MuMu 模拟器**：分辨率 1920×1080（16:9），已登录官服（Official）。
3. **必须在非沙箱 / 有完整权限的环境运行**：MaaCore 会拉起 adb 子进程并写自身目录，
   受限沙箱下会报 `Connection command failed to exec`。

## 配置
把 `config.example.json` 复制为 **`config.json`，与 `arknights-paradox-copilot.exe` 放在同一目录**，并改里面的路径：
- `maa_root`：MAA 安装目录（含 `MaaCore.dll` 与 `resource`）
- `adb_path`：adb.exe 路径（如 MuMu 自带 `...\MuMu\nx_main\adb.exe`）
- `address`：模拟器 adb 地址（MuMu 12 默认 `127.0.0.1:16384`）
- `client_type`：官服填 `Official`

也可以用环境变量 `MAA_ROOT` / `MAA_ADB` / `MAA_ADDR` 覆盖。程序查找配置的顺序：
`config.json`（exe 同级）→ 环境变量 → 内置默认。

## 运行
```bat
arknights-paradox-copilot.exe --version
arknights-paradox-copilot.exe --max 1     :: 自动打 1 个未通过悖论
arknights-paradox-copilot.exe --max 5     :: 最多打 5 个
```
- `--adb` / `--serial` 可覆盖 adb 路径与设备地址。
- 程序自动从任意界面导航到「干员 → 悖论模拟」；误入采购/商店/招募页会自动回主界面重走；
  遇到支付/抽卡确认弹窗只取消、绝不确认。
- 运行产出的 `logs/`、`state/`、`cache/` 都在 exe 同级目录。

> 本项目仅供个人学习自用，请遵守游戏与作业站条款；与鹰角网络、MAA 官方均无关联。
