# 明日方舟「查漏补缺」工具 设计说明（Design Spec）

- 日期：2026-12-02
- 状态：待用户评审
- 作者：lead
- 目录：本仓库 `E:\Workspace\明日方舟查漏补缺`

---

## 1. 背景与目标

玩家在《明日方舟》里常有"哪关还没打、哪个悖论模拟还没过"的盲区，逐个点进游戏核对很费事。本工具要补齐这件事：

1. **查漏（主线 / 支线 / 突袭·磨难）**：扫描玩家通关情况，给出**未完成关卡清单**；对能自动抄作业的关卡直接自动打，缺作业的只列出。
2. **悖论模拟**：枚举已拥有干员，按顺序把**没打过的悖论模拟**用作业站对应干员的作业自动打掉。

交付为**双形态、同一引擎**：① 独立 Python 程序（CLI）；② DSH 插件（命令 + 面板）作为外壳调用引擎。

成功标准：
- 能用一条命令列出"还差哪些关卡（含主线普通/突袭磨难/支线）"，并区分"可自动打 / 缺作业 / 未确认"。
- 能一键把未完成的悖论模拟按顺序自动打完，自动跳过已拥有之外/已完成/失败的。
- 全程有 dry-run 与二次确认；不误消耗理智；识别不确定时**明确标未知、绝不盲打**。

---

## 2. 范围

### In scope
- 主线**普通关**、主线**突袭/磨难**、**支线（别传/插曲）** 的完成度扫描与未完成清单。
- **悖论模拟** 的批量自动通关。
- 作业检索与下载（prts.plus），作业自动战斗（MAA Copilot / ParadoxCopilot）。
- dry-run 报告、执行模式、结果持久化。

### Out of scope（本期不做）
- 剿灭、集成战略（肉鸽）、生息演算、危机合约、保全派驻等其它模式。
- 第三方账号体系 / 云同步 / 多账号管理。
- 自制关卡识别模型训练（用现成 OCR + 模板匹配）。

---

## 3. 关键约束与环境现状

| 项 | 现状 / 决定 |
|---|---|
| 本机 MAA | 已装 **v4.10.5**（`D:\UserDocuments\Desktop\MAA-v4.10.5-win-x64\`，含 `MaaCore.dll`）。**版本偏旧**，**决定升级到最新稳定版 v6.23.3**（`MAA-v6.23.3-win-x64.zip`）。升级须整目录替换（DLL + `resource\`），并重新核对任务参数（`series` 语义、`medicine_expire_days` 等）。 |
| 游戏运行环境 | **MuMu 12 模拟器**（实例0，1920×1080）；官服 `client_type=Official`。连接：adb=`D:\Program Files\Netease\MuMu\nx_main\adb.exe`，地址=`127.0.0.1:16384`，config=`MuMuEmulator12`（回退 `General`）。 |
| Python | 系统 PATH 无 python；使用 **DSH 自带 Python 运行时**（不污染系统）。 |
| OCR | **PaddleOCR**（中文强）；辅以 OpenCV 模板匹配做图标/星级判定。 |
| 分辨率 | 固定分辨率模板 + 启动自检；默认按 MuMu 常用 1280×720 / 1920×1080 适配。 |
| 网络 | 需访问 `https://prts.maa.plus`（作业站 API）、`https://prts.wiki`（备用关卡数据）。 |

> 说明：MAA 版本偏旧是本项目必须先解决的硬约束——悖论模拟的"按职业找人、自动跳过已完成、显示干员名"以及作业站新格式都在新版才有。

---

## 4. 总体架构

```
入口层：  CLI（独立程序）            DSH 插件（命令 + 面板）
              └───────────┬───────────────┘
                     编排层 jobs
        paradox_job（悖论全流程）   story_job（主/支线查漏+抄作业首通）
                          │
     ┌──────────────┬─────┴───────┬───────────────┐
   domain         adapters       config/state
   stage_catalog  maa_runner     connection/cfg
   progress_scanner adb_driver   dry-run/限额
   copilot_repo   vision         result store
   operator_box
```

组件职责：
- **adapters/maa_runner**：封装 MaaCore —— 加载 `MaaCore.dll`、`AsstConnect`（adb 路径+地址）、`AsstAppendTask`（各任务）、`AsstStart`、日志回调、`AsstGetImage` 截图。
- **adapters/adb_driver**：直接操作 MuMu 的 adb（点击/滑动/`screencap`），承担 MaaCore 未开放的"进总览/进图逐关扫描"等通用导航。
- **adapters/vision**：PaddleOCR + 模板匹配，读章节完成度、关卡星级/新关标记；分辨率自检。
- **domain/stage_catalog**：从 `prts.maa.plus/arknights/level` 建全量关卡字典（`stage_id ↔ 展示代号/中文名/章节/是否悖论/是否突袭`）。
- **domain/progress_scanner**：ADB+视觉 → 未完成关卡集合（先章节总览，再进图逐关）。
- **domain/copilot_repo**：按 `stage_id` / 干员查作业、下载完整作业 JSON、短码解析。
- **domain/operator_box**：干员盒（OperBox 识别，或可选 Skland）。
- **config/state**：连接参数、客户端、分辨率、限额、dry-run 开关、结果持久化（JSON）。

设计原则：**纯逻辑（domain）与 IO（adapters）分离**，domain 可离线单测；两条业务流（jobs）只做编排。

---

## 5. 数据源与接口（已锁定）

### 5.1 prts.plus 作业站（真实 API 域名：`https://prts.maa.plus`，无 `/api` 前缀）

统一外壳 `{"status_code":200,"message":...,"data":...}`，字段 **snake_case**。

| 用途 | 方法/路径 | 关键入参 | 关键出参 |
|---|---|---|---|
| 关卡字典 | `GET /arknights/level`（增量可 `GET /arknights/level/v2?lite=true`） | — | `level_id, stage_id, cat_one, cat_two, cat_three, name, width, height` |
| 查作业 | `GET /copilot/query` | `page, limit(≤50), level_keyword, operator, order_by(hot/views/id), desc, type, copilot_ids` | `data{has_next, page, total, data[]}`；`content` **不含 actions** |
| 单作业详情 | `GET /copilot/get/{id}` | `id` | `data.content` 为**字符串**，解析后含完整 `opers/actions/groups/doc` |
| 作业集详情 | `GET /set/get?id=` | `id` | 作业集（含作业 id 列表） |

关键规则（实测）：
- `stage_id` 带 `#f#` 后缀 = **突袭/磨难变体**；无后缀 = 普通/标准。此即"区分普通/磨难"的结构化来源。
- `level_keyword` 只匹配 **中文名 / level_id / stage_id**，**不匹配展示代号（`1-7`）、也不匹配干员名**；匹配不到会**静默返回全量（45323 条）**。→ 必须用 `stage_id` 查询，并校验 `total` 是否合理。
- `cat_one` 取值：`主题曲 / 活动关卡 / 悖论模拟 / 剿灭作战 / 危机合约 / 保全派驻`。
- **悖论模拟**：行特征 `cat_one=悖论模拟`、`cat_three=干员名`、`stage_id=mem_<干员英文代号>_1`、`name=关卡名`。查作业用 `level_keyword=<stage_id>`（可叠加 `operator=<干员名>`）。
- 按干员过滤用 `operator`（`~名` 为排除，逗号分隔多项）。
- `prts://<id>` → 单作业 → `GET /copilot/get/{id}`；`prts://s<id>` → 作业集 → `GET /set/get?id=`。

### 5.2 prts.wiki（备用/补充）
- MediaWiki API：`https://prts.wiki/api.php`。
- 批量枚举：`action=query&list=categorymembers&cmtitle=Category:普通难度关卡|Category:剿灭关卡|Category:悖论模拟关卡`；再按批取 wikitext 正则提取 `关卡id(=stage_id)`、`关卡代号`、`关卡名`、`所属区域`、是否有 `{{突袭关卡信息}}`。
- 归属索引页：`关卡一览/主题曲`、`关卡一览/插曲`、`关卡一览/别传`。
- **主用 prts.maa.plus/arknights/level**（结构化、与作业直接 join）；wiki 仅在需要 wiki 专属分类时补充。

### 5.3 森空岛 Skland（可选）
- `GET https://zonai.skland.com/api/v1/game/player/binding`、`/player/info`，`data.chars` 为干员明细。
- 门槛：需鹰角凭证 + HMAC 签名头。**默认不启用**，干员盒优先用 MAA `OperBox` 识别；Skland 作为可选增强（后续再加）。

---

## 6. 执行引擎（MaaCore）

- 通过 MaaCore C 接口驱动（Python ctypes 或官方 `src/Python/asst/asst.py` 绑定）：`AsstCreate` → `AsstConnect(adb_path, address, config)` → `AsstAppendTask(type, params)` → `AsstStart` → 回调收任务消息 → `AsstStop` → `AsstDestroy`。
- 任务类型使用：`StartUp`（启动官服）、`Fight`、`Copilot`、`ParadoxCopilot`、`OperBox`。
- 截图：`AsstGetImage` 取 PNG buffer 交给 vision。
- 连接：MaaCore 需要 adb 路径与地址；使用 MAA 自带 adb 或 MuMu 的 adb，地址由 MuMu 实例端口决定（启动时探测）。

> MaaCore 集成按官方集成文档的 C 接口实现（`AsstCreate / AsstConnect / AsstAppendTask / AsstStart / AsstGetImage` 等）；精确函数签名、任务 JSON 字段、MuMu adb 端口探测方式在实施计划中按官方协议固定。

---

## 7. 业务流程

### 7.1 悖论模拟 job（paradox_job，一期）
> **实测确认（2026-12-03，真机 MuMu）**：干员界面右上角「…」→ 筛选面板里有「悖论模拟 96」（96 个有悖论的干员）；配合顶部「悖论模拟」标签页以卡片列表展示，每卡底部带「✓ 已通过 / ○ 未通过」状态 + **（可能被截断的）名字**。
> 点开任意卡进入**详情页**：左下角大号显示干员**全名**（如「假日威龙陈」+ 英文名）、状态「✓ 已完成模拟作战 / 未完成」、右下角「开始模拟」按钮。
> **执行方式（A「来一个完成一个」，2026-12-03 确认）**：单趟流，避免"先全扫读名再全打"的双倍黑屏转场——
> 1. 列表页**截图只读 ✓/○ 状态图标**（不点进去）筛出 ○未通过；
> 2. 逐个点进详情页（**仅 1 次转场**）→ OCR 读大号全名 → 当场查该干员作业 → 就在该页「开始模拟」后启动 MAA 单次悖论抄作业 → 打完返回 → 下一个；
> 3. 已完成卡不点、直接跳过；
> 4. **若整屏都是「✓已通过」，点「悖论模拟」排序键做逆向排序，把「○未通过」翻上来**再继续；
> 5. 滚动翻页覆盖全部、按全名去重；dry-run 只识别不点「开始模拟」，真打前二次确认。
>
> **A2 实测要点（2026-12-03，真机反复验证）**：
> - 悖论详情页点「开始模拟」→ 弹出**技能选择**；须按作业 `opers` 里该干员的 `skill` 序号选中对应技能，才会出现大「开始模拟」按钮。
> - `MaaCore` 的 `ParadoxCopilot(filename)` **要求当前已停在「开始模拟」界面**（它只负责点开始+打，不做选技能/导航）；选好技能后由它开打。
> - **成功判据**：打完看**结算后界面左下角的「已完成 / 未完成」**——已完成=过、未完成=没过（不能只信 MAA 任务"done"，有 Bypass 会假成功）。
> - **循环策略「一路往下打」**：点一个做一个，不返回原干员、不做全量预扫；每次只依赖当前屏/当前详情。
> - 返回层级：悖论详情 → 干员详情 → 干员列表（悖论标签）。

1. 取干员盒（`OperBox`）：得到已拥有干员清单及练度。
2. 用 `stage_catalog` 中 `cat_one=悖论模拟` 的行，按干员名匹配出"该干员是否有悖论模拟"。
3. 过滤：仅保留"已拥有且有悖论"的干员，按干员列表顺序排列。
4. `copilot_repo` 按各干员 `stage_id` 查最优作业（`order_by=hot`），下载完整 JSON。
5. 组装 `ParadoxCopilot.list`（本地作业 JSON 路径列表）→ `AsstAppendTask("ParadoxCopilot", {list})` 执行。
6. **跳过已完成由本程序负责**：MaaCore 的 `ParadoxCopilot` 不提供"跳过已完成"（那是 MAA GUI 层行为），因此引擎要自己持久化"哪些悖论已打通"并只把未完成的作业下发；悖论重打不耗理智、无副作用，漏判最多重播一次。
7. 回写结果：每个干员的"已打 / 跳过(已完成) / 跳过(无作业) / 失败"。

> 与用户描述的"干员界面右上角三个点→数干员→逐个进悖论界面确认干员"相比，`OperBox` 直接给出结构化干员盒，更可靠、更快；仅在 OperBox 不可用时回退到逐点（保守实现）。

### 7.2 主线 / 支线 / 突袭 job（story_job，二期）
1. `stage_catalog` 提供全量关卡（主线普通/突袭磨难/支线），按章节/活动分组。
2. `progress_scanner`：
   - **章节总览**：ADB 进"终端→作战"，OCR 读各章节/活动完成度，先定位"未全通"的章节/活动。
   - **进图逐关**：对每个未全通章节，ADB 进地图，OCR+模板读每个节点星级/新关标记 → 具体未完成关卡。
   - 结合 `stage_catalog` 的 stage_id/展示代号把节点映射到关卡；对"普通/突袭"分别判定。
3. 生成**未完成清单**（分类：可自动打 / 缺作业 / 未确认）。
4. 执行模式对"可自动打"的关卡：`copilot_repo` 查作业 → `Copilot` 首通（MAA 自动编队/自动战斗）。
5. 缺作业或未确认：只记录，不盲打。

### 7.3 产出
- 结构化结果 JSON（便于 DSH 面板/二次运行）。
- 人读报告（Markdown 表格）：`章节 / 关卡 / 状态 / 是否可自动打 / 缺失原因`。

---

## 8. 完成度判定策略（核心风险）

- **只认"进图看到的"**：章节完成度 + 每关节点星级/标记，均来自实时截图识别。
- **三态判定**：`已通关 / 未通关 / 未知`。识别置信度低于阈值一律记 `未知`，**不猜、不打**，在报告中单列"需人工确认"。
- **分辨率自检**：启动时校验分辨率与 UI 是否为预期版式，不匹配直接报错并提示，不带着错模板硬跑。
- **对照权威表**：节点 → 关卡映射以 `stage_catalog`（prts.maa.plus/arknights/level）为准，避免"多认/漏认"。
- 该项目最大风险在此，**M0 先做可行性 spike**（见 §12）。

---

## 9. 配置与状态

配置文件（JSON/TOML，仓库内 `config/`）：
- 连接：模拟器类型、adb 路径、地址、`client_type=Official`、分辨率。
- 行为：`dry_run`（默认 true）、理智药/石头上限、`stop_on_fail=true`、`stop_on_non_3star=true`、并发/重试。
- 路径：MaaCore 路径、资源路径、作业缓存目录、结果目录。
- 结果存储：每次运行产出 `results/<timestamp>.json` + 报告；作业 JSON 缓存在 `cache/copilot/`（按 id 去重）。

---

## 10. 安全与默认行为

- **默认 dry-run**：只扫描、列清单、下载作业到缓存，**不 AppendTask 战斗、不消耗理智**。
- **执行需显式**：CLI `--execute` 或 DSH 面板二次确认才真正开打。
- **沿用 MAA 红线**：战斗失败即停队列；非三星结算即停；尊重理智药/石头上限。
- **幂等**：已通关进不进队；无作业只记录；同关卡不重复打。
- **可中断**：任意时刻 Ctrl+C / 面板"停止"→ `AsstStop`，输出已完成/未完成。

---

## 11. 错误处理

| 情况 | 处理 |
|---|---|
| 模拟器未启动 / 连接失败 | 明确报错 + 拉起指引（含 MuMu adb 端口探测失败原因），不静默重试 |
| 识别置信度低 | 该关卡/章节标"未知"，跳过，不参与自动打 |
| 作业查询 `total` 异常（=全量） | 视为"未命中"，记"缺作业"，防误用全量 |
| 作业下载失败 / 无作业 | 记录并继续，不中断整批 |
| 战斗失败 / 理智不足 | 停止队列，输出已完成 vs 未完成 |
| prts.maa.plus 网络异常 | 重试有限次后退化为"仅用缓存/仅扫描"，报告标注数据新鲜度 |

---

## 12. 测试策略

- **视觉**：录制真实截图 → 离线单测（图 → 期望完成度/星级）。
- **数据层**：`/arknights/level`、`/copilot/query`、`/copilot/get/{id}` 用**录制响应**做 mock，验证 `stage_id` 匹配、`#f#` 突袭区分、悖论 `mem_*` 映射、短码解析。
- **编排**：dry-run 全流程 + 状态机单测（幂等、失败停止、未知跳过）。
- **实机验收（MuMu）**：单干员悖论 → 单章扫描 → 单关抄作业首通 → 全量，逐档验收。

---

## 13. 分期里程碑与验收

| 里程碑 | 内容 | 验收标准 |
|---|---|---|
| **M0 可行性 spike**（最大风险先验） | 在 MuMu 实机验证"进章节总览→进图→稳定读出某章哪些关没打" | 对至少 1 个主线章节 + 1 个支线，识别结果与游戏内一致；错判率可接受或明确可改进 |
| **M1** 数据层 + 悖论全自动 | `stage_catalog` + `copilot_repo` + `paradox_job` | 能列出未完成悖论并以 `ParadoxCopilot` 自动打完，正确跳过已完成/未拥有/失败 |
| **M2** 主线/支线/突袭查漏 + 抄作业首通 | `progress_scanner` + `story_job` | 输出完整未完成清单（分类），能对可自动打的关卡抄作业首通 |
| **M3** DSH 插件外壳 + 面板 | 命令 + 图形面板调用引擎 | 在 DSH 内一条命令看到清单、确认后执行 |

---

## 14. 风险与未决

- **R1 视觉识别稳定性**（最高）：皮肤/活动版式变化会影响模板；缓解=分辨率自检 + 未知即跳过 + 离线截图回归测试。M0 先行验证。
- **R2 MAA 版本升级**：需升级到 v6.23.x 级；升级过程要备份现有配置。
- **R3 作业质量**：作业站作业可能练度不匹配导致失败；缓解=优先 hot、失败即停并记录，可手动换作业。
- **R4 prts.maa.plus 非公开稳定 API**：字段可能变动；缓解=响应 mock + 运行期校验 `status_code`/`total`。
- **未决**：Skland 干员盒是否作为 M1 可选增强（默认不做，`OperBox` 优先）。

---

## 15. 附录

### 15.1 本机探测结果
- MAA v4.10.5：`D:\UserDocuments\Desktop\MAA-v4.10.5-win-x64\MAA.exe` + `MaaCore.dll`。
- 无 python/dotnet/node/git/adb 于 PATH；DSH 自带 Python 可用。
- 当前无模拟器进程、无 adb 设备。
- MuMu 12 已装于 `D:\Program Files\Netease\MuMu`（实例0 adb 端口 16384，分辨率 1920×1080）。
- MaaCore Python 绑定：可整包复用官方 `src/Python/asst`（`__init__.py/asst.py/utils.py`，纯 ctypes，需 Python ≥3.10）；`Asst.load(path)` 传 MAA 根目录（含 `resource\`）；`AsstGetImage` 返回 PNG（缓存图，静止取图前需 `AsstAsyncScreencap`）。

### 15.2 已锁定接口要点（prts.maa.plus）
- `GET /arknights/level` → 关卡字典（`stage_id` 为作业 join 键）。
- `GET /copilot/query?level_keyword=<stage_id>` → 作业列表（`content` 无 actions）。
- `GET /copilot/get/{id}` → 完整作业（`data.content` 是字符串需二次解析）。
- `prts://<id>` / `prts://s<id>` 短码规则。
