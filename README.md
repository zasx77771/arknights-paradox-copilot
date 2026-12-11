# 明日方舟 · 悖论模拟自动查漏补缺（MAA 驱动）

用 Python 调用 [MaaCore](https://github.com/MaaAssistantArknights/MaaAssistantArknights) 自动识别并
「点一个打一个」通关玩家尚未完成的**干员悖论模拟**：读「悖论模拟」列表每张卡的 ✓已通过/○未通过 →
对未通过的点进详情读干员全名（中文 + 英文双信号纠正）→ 到 [prts.plus](https://prts.plus) 查作业 →
按作业里该干员的技能序号选技能 → 由 MAA 抄作业自动战斗 → 看**结算页左下角「已完成 / 未完成」**判定成败 → 继续下一个。

> ⚠️ 本项目仅供个人学习与自用。请遵守游戏与作业站的使用条款，不要高频滥用。本项目与鹰角网络、MAA 官方均无关联。

---

## 特性
- 自动遍历「干员 → 悖论模拟」列表，识别 ✓/○ 状态与干员名
- 中文名 OCR + 英文代号双信号匹配关卡；模糊纠正（如"优白→仇白""泰→黍"）；个别英文≠内部代号用别名兜底（如 锏/Degenbrecher → mem_blkkgt_1）
- 按作业 `opers` 的技能序号在技能弹窗里选技能，再交给 MAA 抄作业
- 每场打完以**结算左下角「已完成/未完成」**判定；失败/认不准自动跳过，不死循环
- 逐条写日志（干员 / 关卡 / 作业号 / 技能 / 是否完成）

## 前置依赖（重要）
1. Windows 64 位 + **Python 3.10+**
2. **MAA (MaaAssistantArknights) 核心 ≥ v6.23.3（下限；更高版本通常兼容）**：需要其 `MaaCore.dll` 与 `resource/` 目录（本项目只调用，不修改 MAA）。核心版本以 MAA `get_version()` 或程序内显示的版本为准，安装目录名（如 `MAA-v4.10.5-win-x64`）不代表核心版本；实测核心 v6.23.3 满足要求。
3. **MuMu 模拟器，分辨率以 1920×1080 为基准自动按截图尺寸缩放**，支持同比例（16:9）的 1280×720 / 1600×900 / 2560×1440 等；建议 1920×1080，已登录官服（`Official`）。
4. Python 包：`pip install -r requirements.txt`（RapidOCR / onnxruntime / opencv 等）

## 配置
编辑 `config/default.json`（把默认值改成你机器上的实际路径）：
| 字段 | 说明 |
|---|---|
| `maa_root` | MAA 安装目录，目录下需有 `MaaCore.dll` 与 `resource/` |
| `adb_path` | adb.exe 路径，例如 MuMu 自带 `...\MuMu\nx_main\adb.exe` |
| `address` | 模拟器 adb 地址；MuMu 12 默认 `127.0.0.1:16384` |
| `client_type` | 官服填 `Official` |

## 运行
工程根目录下直接运行（脚本内部已把仓库根加入 `sys.path`）：
```bash
python scripts/stream_run.py --max 5        # 自动把最多 5 个未完成悖论打到完成
python scripts/stream_run.py --max 1        # 先打 1 个试试
python scripts/stream_paradox.py --max 8    # 只识别 + 配对作业（预览，不真打）
python scripts/scan_paradox.py --max-cards 4# 只读：读本屏未通过的干员全名
python scripts/smoke_connect.py             # 只测 MAA 能否连接模拟器
```
> `scripts/py.ps1`、`scripts/git.ps1` 是开发时在受限沙箱里用的封装（`py.ps1` 里写死了某个 Python 路径）；普通桌面环境**可忽略**它们，直接 `python scripts/xxx.py` 即可。

> ⚠️ **必须在非沙箱 / 有完整权限的环境运行**：MaaCore 会拉起 adb 子进程并写自身目录（日志等），受限沙箱（workspace-write）下会报 `Connection command failed to exec`。

## 日志
- `logs/paradox_runs.log`（人读）与 `logs/paradox_runs.jsonl`（机器读）：每次每个干员一条，字段 `time / operator / stage_id / copilot_id / skill / success / error`，自动追加、不覆盖历史。

## 目录结构
```
arktools/            核心库
  prts/              作业站(prts.plus) 客户端：关卡字典、作业查询/下载、短码
  maa/               MaaCore 薄封装（连接/任务/截图/回调）
  paradox/           悖论界面识别与操作（ocrgrid/adb）与分辨率缩放（geometry.py）
  domain/            纯逻辑：模型、悖论计划、状态
  jobs/              编排
  cli.py             命令行入口
asst/                官方 MAA 的 Python ctypes 绑定（AGPL-3.0，原样引入）
scripts/             运行脚本；diag_*/ocr_* 等为开发调试探针，可忽略
config/default.json  配置
tests/               单元测试（python -m unittest discover -s tests -v）
docs/                设计说明与实施计划
logs/                运行日志
```

## 已知限制
- 分辨率自适应：以 1920×1080 为基准按比例缩放，适用于 16:9；非 16:9 需另行适配。
- 目前只实现**悖论模拟**；主线/支线/突袭的"查漏扫描"尚未实现。
- 依赖 prts.plus 的**非官方**接口，字段可能变动。
- 技能弹窗 / 卡片坐标为经验值，遇到版式变化可能需微调。
- 若「悖论模拟」不在干员列表顶部维度（顶部是「等级｜稀有度｜防御」等其它维度时看不到它），脚本会自动点右上「⋯」打开维度/排序面板并把它切出来；该操作依赖固定坐标（`MORE_XY` / `PANEL_CLOSE_XY`，1920×1080），非 1920×1080 需自行核对。
- 自动导航只点白名单按钮（干员 / 悖论模拟 / 左上「小房子⌂」/ ⋯ / ✕ / 返回，以及危险弹窗里的「取消」）；误入采购中心、商店、招募或**任意未知页面**会自动点左上「小房子」回主界面重走；一旦检测到支付 / 抽卡确认弹窗，一律走**取消**、绝不确认，连按返回仍消不掉则直接中止（`RuntimeError`），宁可停下也不误点。

## 许可
本项目以 **GNU AGPL-3.0** 开源（因依赖同样为 AGPL-3.0 的 MAA）。见 [LICENSE](LICENSE)。

第三方与数据来源：
- **MaaAssistantArknights (MAA)**：AGPL-3.0，<https://github.com/MaaAssistantArknights/MaaAssistantArknights>（`asst/` 绑定与运行时 `MaaCore.dll` 均来自 MAA）
- **RapidOCR**：Apache-2.0
- **作业数据**：<https://prts.plus>（非官方 API，个人学习用途）
