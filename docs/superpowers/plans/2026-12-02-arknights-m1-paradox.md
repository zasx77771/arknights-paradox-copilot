# 明日方舟查漏补缺 · 一期（数据层 + 悖论全自动）实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 用 Python 引擎驱动 MaaCore，自动把玩家"未完成的悖论模拟"按顺序抄作业打完并输出结果清单；同时建好可复用的关卡字典、作业检索、MaaCore 运行封装、配置与状态等基础，供二期复用。

**Architecture:** 分层——`domain`（纯逻辑，可离线单测）/ `adapters`（MaaCore、HTTP）/ `jobs`（编排）/ `cli`（入口）。一期不含任何 OCR/视觉，零第三方依赖（标准库 urllib + unittest）。

**Tech Stack:** Python ≥3.10（DSH 自带运行时）；MaaCore 官方 `asst` ctypes 绑定（整包 vendored）；urllib（HTTP）；unittest（测试）。

**Spec:** `docs/superpowers/specs/2026-12-02-arknights-completion-tool-design.md`

> 说明（范围）：本计划只覆盖**一期 M1**（数据层 + 悖论全自动），它独立可交付、不依赖 M0 视觉 spike。M0（进图读完成度可行性 spike）、M2（主线/支线查漏 + 抄作业首通）、M3（DSH 插件外壳）将各自单独出计划，在本计划 M1 落地、且 M0 出结论后再写。

---

## Global Constraints

- Python ≥3.10，Windows x64。本计划所有 `python` 指 DSH 自带运行时 `C:\Users\wap27\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe`（下称 `$PY`）。命令均在仓库根 `E:\Workspace\明日方舟查漏补缺` 下执行。
- **零第三方依赖**：HTTP 用 `urllib.request`，测试用 `unittest`。不得引入 requests/opencv/paddle（那是一期以外的事）。
- 作业站 base = `https://prts.maa.plus`，无 `/api` 前缀；响应字段 **snake_case**，顶层 `status_code==200` 才算成功。
- 查作业**必须**用 `stage_id` 作为 `level_keyword`，禁用展示代号（`1-7`）；命中必须校验（返回项的 `content.stage_name` 需与目标 `stage_id` 匹配），否则视为"未命中"。
- MAA 目标 **v6.23.3**；`Asst.load(path)` 传 MAA 根目录（含 `MaaCore.dll` 与 `resource\`）。
- 连接：adb=`D:\Program Files\Netease\MuMu\nx_main\adb.exe`，address=`127.0.0.1:16384`，config=`MuMuEmulator12`（回退 `General`），触控 `maatouch`，`client_type=Official`。
- **默认 dry-run**：只查询/列清单/下载作业到缓存，**绝不 AppendTask 战斗**。真打需 `--execute`。
- 悖论"跳过已完成"由本程序状态文件负责（MaaCore `ParadoxCopilot` 不提供该能力）；悖论重打不耗理智。
- 中文界面与报告。

## Review Focus

一期代码最容易被"想当然"踩到的五处，及其期望行为（对应测试已钉到各任务）：

1. **`level_keyword` 传展示代号 → 后端静默返回全量**：任何按关卡查作业，必须用 `stage_id` 且校验命中，命中失败返回空并记"缺作业"，绝不把全量当成该关作业。
2. **`/copilot/get/{id}` 的 `data.content` 是字符串**：必须二次 `json.loads`；拿到非字符串/解析失败要当错误而非静默。
3. **`ParadoxCopilot.list` 两种形态**：`{id,filename}` 对象数组与纯路径字符串数组都要能构造；本期统一用对象形态（带 id 便于回填结果）。
4. **`AsstGetImage` 返回 PNG 且是缓存图**：一期暂不取图，但封装层要明确注释；一经调用不得假设是裸 RGB 或实时图。
5. **状态过滤**：只下发"未完成"的悖论；已完成（状态文件里有）或未拥有（不在 OperBox）的不得进列表。

---

## 文件结构

```
E:\Workspace\明日方舟查漏补缺\
  asst/                     # 从官方 v6.23.3 整包拷贝的 ctypes 绑定（__init__.py/asst.py/utils.py）
  arktools/
    __init__.py
    config.py               # Config dataclass + load_config(path) + 校验
    prts/
      __init__.py
      http.py               # http_get_json(url, params) -> dict（urllib + 状态码校验）
      level_catalog.py      # parse/load 关卡字典 -> list[Stage]；paradox_for_operator
      copilot_repo.py       # query/stage 命中校验、get 详情、shortcode 解析
    maa/
      __init__.py
      runner.py             # MaaRunner：load/connect/run_tasks/get_image + build_paradox_task
    domain/
      __init__.py
      models.py             # Stage / Operator / ParadoxPlanItem / ParadoxReport
      state.py              # StateStore（已完成悖论持久化）
      paradox_plan.py       # plan_paradox(...) 纯函数
    jobs/
      __init__.py
      paradox_job.py        # run_paradox(cfg, client, runner, dry_run)
    cli.py                  # argparse 入口：paradox [--execute]
  config/
    default.json
  tests/
    fixtures/               # 录制的响应样本（本计划内以字面量构造）
    test_*.py
  state/                    # 运行期生成
  cache/copilot/            # 运行期生成（作业 JSON 缓存）
  results/                  # 运行期生成
```

---

### Task 1: 项目骨架 + 配置

**Files:**
- Create: `arktools/__init__.py`, `arktools/config.py`, `config/default.json`, `tests/test_config.py`, `.gitignore`

**Interfaces:**
- Produces:
  - `class Config`（dataclass）字段：`maa_root: str, adb_path: str, address: str, config_name: str, touch_mode: str, client_type: str, dry_run: bool, result_dir: str, cache_dir: str, state_path: str`
  - `def load_config(path: str | None = None) -> Config`：读 JSON，缺省用内置默认；环境变量 `MAA_ROOT`/`MAA_ADB`/`MAA_ADDR` 覆盖；`maa_root` 下缺 `MaaCore.dll` 时抛 `ConfigError`。
  - `class ConfigError(Exception)`

- [ ] **Step 1: 写失败测试** `tests/test_config.py`

```python
import json, os, tempfile, unittest
from arktools.config import load_config, ConfigError, Config

class TestConfig(unittest.TestCase):
    def test_defaults_have_dry_run_true(self):
        cfg = load_config(None, _skip_maa_check=True)
        self.assertTrue(cfg.dry_run)
        self.assertEqual(cfg.client_type, "Official")
        self.assertEqual(cfg.address, "127.0.0.1:16384")

    def test_missing_maacore_raises(self):
        d = tempfile.mkdtemp()
        with self.assertRaises(ConfigError):
            load_config(None, _maa_root_override=d)
```

- [ ] **Step 2: 运行确认失败** `$PY -m unittest tests.test_config -v` → 期望 ImportError/AttributeError。

- [ ] **Step 3: 实现** `arktools/config.py`
  - `Config` dataclass 及默认常量（DEFAULTS 字典，对应 `config/default.json` 内容）。
  - `load_config(path=None, _skip_maa_check=False, _maa_root_override=None)`：加载合并 → 构造 Config → 校验 `Path(maa_root)/"MaaCore.dll"` 存在（`_skip_maa_check`/`_maa_root_override` 仅供测试）。
  - 写 `config/default.json`（同上默认值）与 `.gitignore`（忽略 `state/ cache/ results/ __pycache__/ *.pyc`）。
  - `git init && git add -A && git commit -m "chore: scaffold + config"`。

- [ ] **Step 4: 运行确认通过** `$PY -m unittest tests.test_config -v` → PASS。

---

### Task 2: 作业站 HTTP 客户端

**Files:**
- Create: `arktools/prts/__init__.py`, `arktools/prts/http.py`, `tests/test_prts_http.py`

**Interfaces:**
- Produces:
  - `BASE_URL = "https://prts.maa.plus"`
  - `class PrtsError(Exception)`
  - `def http_get_json(url: str, params: dict | None = None, timeout: float = 15.0, _opener=None) -> dict`：GET，`urlencode`（`doseq` 支持列表），返回解码后的完整信封 dict；HTTP 非 200 或信封 `status_code != 200` 抛 `PrtsError`；`_opener` 供测试注入。
  - `def get_data(envelope: dict)`：返回 `envelope["data"]`。

- [ ] **Step 1: 写失败测试** `tests/test_prts_http.py`

```python
import io, json, unittest
from arktools.prts.http import http_get_json, PrtsError

def fake_opener(payload_bytes, http_status=200):
    class R:
        status = http_status
        def read(self): return payload_bytes
        def __enter__(self): return self
        def __exit__(self,*a): pass
    return lambda req, timeout=15.0: R()

class TestHttp(unittest.TestCase):
    def test_ok_envelope(self):
        op = fake_opener(json.dumps({"status_code":200,"data":[1,2]}).encode())
        env = http_get_json("https://x/y", {"a":1}, _opener=op)
        self.assertEqual(env["data"], [1,2])

    def test_non_200_status_code_raises(self):
        op = fake_opener(json.dumps({"status_code":404,"message":"no"}).encode())
        with self.assertRaises(PrtsError):
            http_get_json("https://x/y", _opener=op)
```

- [ ] **Step 2: 运行确认失败** `$PY -m unittest tests.test_prts_http -v`。

- [ ] **Step 3: 实现** `arktools/prts/http.py`（urllib + 上述规则）。

- [ ] **Step 4: 运行确认通过**；`git add -A && git commit -m "feat: prts http client"`。

---

### Task 3: 关卡字典

**Files:**
- Create: `arktools/domain/__init__.py`, `arktools/domain/models.py`（先放 `Stage`）, `arktools/prts/level_catalog.py`, `tests/test_level_catalog.py`, `tests/fixtures/levels_sample.json`

**Interfaces:**
- Consumes: `http_get_json`(Task2)。
- Produces:
  - `models.Stage`（frozen dataclass）：`level_id, stage_id, cat_one, cat_two, cat_three, name`，`width:int|None=None, height:int|None=None`；属性 `is_raid -> bool`（`stage_id.endswith("#f#")`）、`is_paradox -> bool`（`cat_one=="悖论模拟"`）。
  - `class LevelCatalog`：`stages: list[Stage]`；`def find(stage_id)->Stage|None`；`def paradox_for_operator(name: str)->Stage|None`（`is_paradox and cat_three==name` 取首个）。
  - `def parse_levels(rows: list[dict]) -> list[Stage]`
  - `def load_catalog(client=None)->LevelCatalog`（`GET /arknights/level` → `get_data` → `parse_levels`）。

- [ ] **Step 1: 写失败测试** `tests/test_level_catalog.py`（fixture 用真实形态：主题曲 `{"level_id":"main/06-07","stage_id":"main_06-07","cat_one":"主题曲","cat_two":"第六章","cat_three":"","name":"局部坏死"}`；突袭 `stage_id":"main_06-07#f#"`；悖论 `{"level_id":"obt/memory/level_memory_demkni_1","stage_id":"mem_demkni_1","cat_one":"悖论模拟","cat_two":"重装","cat_three":"塞雷娅","name":"死路"}`）

```python
import json, unittest, pathlib
from arktools.prts.level_catalog import parse_levels, LevelCatalog
FX = json.loads(pathlib.Path("tests/fixtures/levels_sample.json").read_text("utf-8"))

class TestLevelCatalog(unittest.TestCase):
    def setUp(self):
        self.cat = LevelCatalog(parse_levels(FX["data"]))
    def test_raid_flag(self):
        self.assertTrue(self.cat.find("main_06-07#f#").is_raid)
        self.assertFalse(self.cat.find("main_06-07").is_raid)
    def test_paradox_for_operator(self):
        s = self.cat.paradox_for_operator("塞雷娅")
        self.assertEqual(s.stage_id, "mem_demkni_1")
        self.assertIsNone(self.cat.paradox_for_operator("不存在干员"))
```

- [ ] **Step 2: 运行确认失败**。
- [ ] **Step 3: 实现** models/level_catalog + 写 fixture 文件。
- [ ] **Step 4: 通过 + commit** `feat: level catalog`。

---

### Task 4: 作业检索（查 + 取详情 + 短码）

**Files:**
- Create: `arktools/prts/copilot_repo.py`, `tests/test_copilot_repo.py`, `tests/fixtures/copilot_query_sample.json`, `tests/fixtures/copilot_detail_sample.json`

**Interfaces:**
- Consumes: `http_get_json`、`get_data`、`models.Stage`。
- Produces:
  - `def query_copilots(stage_id: str, order_by="hot", limit=50, client=None) -> list[dict]`：`GET /copilot/query`，params `{"level_keyword": stage_id, "order_by": order_by, "limit": limit, "page": 1}`，返回 `data["data"]`（作业摘要列表）。
  - `def first_matching_copilot_id(stage_id: str, client=None) -> int | None`：调用 `query_copilots`，遍历每项对 `content` 做 `json.loads`，仅当解析出的 `stage_name == stage_id` 时视为命中（**防静默全量**），返回首个 `id`；无命中返回 `None`。
  - `def get_copilot(copilot_id: int, client=None) -> dict`：`GET /copilot/get/{id}`；`data["content"]` 为字符串→`json.loads`；非字符串或解析失败抛 `PrtsError`；返回作业 dict（含 `opers/actions`）。
  - `def parse_shortcode(code: str) -> tuple[str, int]`：`prts://s<id>`→`("operation-set", id)`；`prts://<id>`→`("operation", id)`；`maa://<id>`→`("legacy", id)`；非法抛 `ValueError`。

- [ ] **Step 1: 写失败测试** `tests/test_copilot_repo.py`

```python
import json, unittest, pathlib
from unittest import mock
import arktools.prts.copilot_repo as repo
from arktools.prts.http import PrtsError

class TestCopilotRepo(unittest.TestCase):
    def test_match_filters_out_wrong_stage(self):
        summ = json.loads(pathlib.Path("tests/fixtures/copilot_query_sample.json").read_text("utf-8"))["data"]["data"]
        with mock.patch.object(repo, "query_copilots", return_value=summ):
            cid = repo.first_matching_copilot_id("mem_demkni_1")
            self.assertEqual(cid, 111335)  # 名字叫"死路"的假样本里正确那条

    def test_shortcode(self):
        self.assertEqual(repo.parse_shortcode("prts://s123"), ("operation-set",123))
        self.assertEqual(repo.parse_shortcode("prts://123"), ("operation",123))
        self.assertEqual(repo.parse_shortcode("maa://123"), ("legacy",123))
        with self.assertRaises(ValueError):
            repo.parse_shortcode("http://x")

    def test_get_copilot_parses_string_content(self):
        env = json.loads(pathlib.Path("tests/fixtures/copilot_detail_sample.json").read_text("utf-8"))
        with mock.patch.object(repo, "http_get_json", return_value=env):
            obj = repo.get_copilot(111335)
            self.assertIn("actions", obj)
```

- [ ] **Step 2: 运行确认失败**。
- [ ] **Step 3: 实现** + 两个 fixture（`query` 样本含 1 条 stage_name=`mem_demkni_1`、1 条别的关卡；`detail` 样本 `data.content` 为字符串且含 `actions`）。
- [ ] **Step 4: 通过 + commit** `feat: copilot repo`。

---

### Task 5: MaaCore 运行封装

**Files:**
- Create: `asst/`（整包拷贝官方 `src/Python/asst` 的 `__init__.py/asst.py/utils.py`，来源：升级后的 v6.23.3 目录 `.../MAA-v6.23.3-win-x64/Python/asst/`），`arktools/maa/__init__.py`, `arktools/maa/runner.py`, `tests/test_maa_runner.py`

**Interfaces:**
- Produces:
  - `def build_paradox_task(items: list[dict]) -> dict`：返回 `{"list": [{"id": it["id"], "filename": it["filename"]}, ...]}`。
  - `class MaaRunner`：`__init__(maa_root, adb_path, address, config_name="MuMuEmulator12", touch_mode="maatouch")`；`load()`（校验 `MaaCore.dll` 存在后 `Asst.load(path=maa_root)`，缺则抛 `RuntimeError`）；`connect()->bool`；`run_tasks(tasks: list[tuple[str,dict]]) -> None`（逐个 `append_task` 后 `start()` 并等待 `running()` 结束）；`get_image(size_bytes=None)->bytes|None`（注释：PNG 缓存图，静止场景需先 `AsstAsyncScreencap`）；`close()`。

- [ ] **Step 1: 写失败测试** `tests/test_maa_runner.py`（不加载真 DLL）

```python
import tempfile, pathlib, unittest
from arktools.maa.runner import build_paradox_task, MaaRunner

class TestMaaRunner(unittest.TestCase):
    def test_build_paradox_task_object_form(self):
        t = build_paradox_task([{"id":1,"filename":"a.json"},{"id":2,"filename":"b.json"}])
        self.assertEqual(t, {"list":[{"id":1,"filename":"a.json"},{"id":2,"filename":"b.json"}]})
    def test_load_missing_maacore_raises(self):
        d = tempfile.mkdtemp()
        with self.assertRaises(RuntimeError):
            MaaRunner(d, "adb", "127.0.0.1:16384").load()
```

- [ ] **Step 2: 运行确认失败**。
- [ ] **Step 3: 实现**：vendored `asst/` + runner（`load` 先做 `Path(maa_root,"MaaCore.dll").exists()` 检查；真正 `Asst.load` 包 try/except 转 `RuntimeError`）。
- [ ] **Step 4: 通过 + commit** `feat: maa runner`。

---

### Task 6: 领域模型 + 悖论计划（纯函数）

**Files:**
- Modify: `arktools/domain/models.py`（追加 `Operator`, `ParadoxPlanItem`, `ParadoxReport`）
- Create: `arktools/domain/paradox_plan.py`, `tests/test_paradox_plan.py`

**Interfaces:**
- Consumes: `Stage`、`LevelCatalog`(Task3)。
- Produces:
  - `models.Operator`（dataclass）：`name: str, own: bool = True, elite: int = 0, level: int = 0`。
  - `models.ParadoxPlanItem`（dataclass）：`operator_name, stage_id, copilot_id: int, filename: str`。
  - `models.ParadoxReport`（dataclass）：`generated_at: str, dry_run: bool, to_run: list, skipped: list, executed: bool = False`（`to_run` 元素为 `ParadoxPlanItem`；`skipped` 元素为 `{"operator","reason"}`）。
  - `def plan_paradox(operators: list[Operator], catalog: LevelCatalog, resolve_copilot, completed_ids: set[str]) -> tuple[list[ParadoxPlanItem], list[dict]]`：遍历**顺序**；对每个 `operators` 中 `own=True` 的干员，`catalog.paradox_for_operator(name)` → 无则 `skipped(reason="无悖论模拟")`；`stage_id in completed_ids` → `skipped(reason="已完成")`；`resolve_copilot(stage_id)` 返回 `(copilot_id, filename)` 或 `None`，`None`→`skipped(reason="缺作业")`；否则 `to_run.append(...)`。

- [ ] **Step 1: 写失败测试** `tests/test_paradox_plan.py`

```python
import unittest
from arktools.domain.models import Stage, Operator
from arktools.prts.level_catalog import LevelCatalog
from arktools.domain.paradox_plan import plan_paradox

def cat():
    return LevelCatalog([Stage("obt/x","mem_demkni_1","悖论模拟","重装","塞雷娅","死路")])

class TestPlan(unittest.TestCase):
    def test_basic(self):
        plan, skipped = plan_paradox([Operator("塞雷娅",True)], cat(),
                                     lambda sid: (111335,"a.json") if sid=="mem_demkni_1" else None,
                                     set())
        self.assertEqual(len(plan),1); self.assertEqual(plan[0].copilot_id,111335)
    def test_skip_completed(self):
        plan, skipped = plan_paradox([Operator("塞雷娅",True)], cat(),
                                     lambda sid:(1,"a.json"), {"mem_demkni_1"})
        self.assertEqual(plan, []); self.assertEqual(skipped[0]["reason"],"已完成")
    def test_skip_no_paradox(self):
        plan, skipped = plan_paradox([Operator("阿米娅",True)], cat(), lambda s:None, set())
        self.assertEqual(skipped[0]["reason"],"无悖论模拟")
```

- [ ] **Step 2: 失败** → **Step 3: 实现** → **Step 4: 通过 + commit** `feat: paradox plan`。

---

### Task 7: 状态持久化

**Files:**
- Create: `arktools/domain/state.py`, `tests/test_state.py`

**Interfaces:**
- Produces:
  - `class StateStore`：`__init__(path: str)`；`load()->dict`（无文件返回 `{}`）；`completed_ids()->set[str]`；`mark_completed(stage_id: str)`；`save()`；`record_result(stage_id, status)`（`status ∈ {"success","failed","skipped"}`）。文件 JSON 结构 `{"paradox": {stage_id: {"status":.., "ts":..}}}`。

- [ ] **Step 1: 写失败测试** `tests/test_state.py`（`mark_completed` 后 `completed_ids()` 含该 id；重开 `StateStore` 后仍在）。
- [ ] **Step 2: 失败** → **Step 3: 实现** → **Step 4: 通过 + commit** `feat: state store`。

---

### Task 8: 悖论编排 job

**Files:**
- Create: `arktools/jobs/__init__.py`, `arktools/jobs/paradox_job.py`, `tests/test_paradox_job.py`

**Interfaces:**
- Consumes: 全部上游。注入依赖以便测试：`run_paradox(cfg, *, client, runner, operators: list[Operator], catalog, resolve_copilot, state: StateStore, dry_run: bool) -> ParadoxReport`。
  - 其中 `resolve_copilot(stage_id) -> tuple[int, str] | None` 由 CLI/上层提供（内部实现=用 `copilot_repo.first_matching_copilot_id` + `get_copilot` 存缓存文件，返回 `(id, filename)`）。
- Produces:
  - `run_paradox(...)`：调用 `plan_paradox` → 组装 report；若 `dry_run=True` **不触碰 runner**（不 append）；否则 `runner.run_tasks([("ParadoxCopilot", build_paradox_task([...]))])`，成功后对每个 `to_run` 的 `stage_id` 调 `state.mark_completed`，失败记 `failed`；`report.executed=True`；落盘 report JSON 到 `cfg.result_dir`。

- [ ] **Step 1: 写失败测试** `tests/test_paradox_job.py`（用 FakeRunner 记录调用）

```python
import unittest, tempfile, os
from arktools.domain.models import Operator, Stage
from arktools.prts.level_catalog import LevelCatalog
from arktools.domain.state import StateStore
from arktools.jobs.paradox_job import run_paradox
from arktools.config import load_config

class FakeRunner:
    def __init__(self): self.calls=[]
    def run_tasks(self, tasks): self.calls.append(tasks)

def cfg():
    return load_config(None, _skip_maa_check=True)

class TestJob(unittest.TestCase):
    def test_dry_run_no_battle(self):
        r=FakeRunner(); st=StateStore(os.path.join(tempfile.mkdtemp(),"s.json"))
        cat=LevelCatalog([Stage("x","mem_demkni_1","悖论模拟","重装","塞雷娅","死路")])
        rep=run_paradox(cfg(), client=None, runner=r, operators=[Operator("塞雷娅")],
                        catalog=cat, resolve_copilot=lambda s:(1,"a.json"), state=st, dry_run=True)
        self.assertEqual(r.calls, []); self.assertEqual(len(rep.to_run),1); self.assertFalse(rep.executed)
    def test_execute_appends_paradox(self):
        r=FakeRunner(); st=StateStore(os.path.join(tempfile.mkdtemp(),"s.json"))
        cat=LevelCatalog([Stage("x","mem_demkni_1","悖论模拟","重装","塞雷娅","死路")])
        rep=run_paradox(cfg(), client=None, runner=r, operators=[Operator("塞雷娅")],
                        catalog=cat, resolve_copilot=lambda s:(1,"a.json"), state=st, dry_run=False)
        self.assertTrue(rep.executed); self.assertEqual(r.calls[0][0][0], "ParadoxCopilot")
        self.assertIn("mem_demkni_1", st.completed_ids())
```

- [ ] **Step 2: 失败** → **Step 3: 实现** → **Step 4: 通过 + commit** `feat: paradox job`。

---

### Task 9: CLI 入口

**Files:**
- Create: `arktools/cli.py`, `tests/test_cli.py`

**Interfaces:**
- Produces:
  - `def build_parser() -> argparse.ArgumentParser`：子命令 `paradox`，`--execute`（store_true，默认 False→dry-run），`--config`，`--out`。
  - `def main(argv: list[str]) -> int`：解析 → `load_config` → 实机装配：`MaaRunner.load()/connect()` → `run_tasks([("StartUp",{"client_type":"Official","start_game_enabled":True}),("OperBox",{})])` 拿干员 → `load_catalog()` → 构造 `resolve_copilot`（查+缓存） → `run_paradox` → 打印 + 写 Markdown 报告；`dry_run = not args.execute`。
- 测试只覆盖解析与 dry-run 短路（真实装配用 `unittest.mock` 打桩 `run_paradox`）。

- [ ] **Step 1: 写失败测试** `tests/test_cli.py`：`build_parser().parse_args(["paradox"])` → `namespace.execute is False`；`parse_args(["paradox","--execute"]).execute is True`；`main(["paradox"])` 在 mock `cli.run_paradox` 与 `cli.build_runner` 下返回 0。
- [ ] **Step 2: 失败** → **Step 3: 实现**（把实机装配拆成可 patch 的 `build_runner(cfg)` 与 `collect_operators(runner)` 便于测试）。
- [ ] **Step 4: 通过 + commit** `feat: cli paradox`。

---

### Task 10: 实机联调与验收（MuMu，需用户在场）

**Files:** 无新增（可能微调 config）。
- [ ] **Step 1:** 确认 MAA 已升级到 v6.23.3（整目录替换），MuMu 已启动、官服已登录。
- [ ] **Step 2: dry-run 验收** `$PY -m arktools.cli paradox`（或 `python -m arktools.cli`）：输出"未完成悖论清单"，每项含干员名/关卡/作业 id；**不消耗任何理智**。
- [ ] **Step 3: execute 验收** `$PY -m arktools.cli paradox --execute`：日志显示 `ParadoxCopilot` 逐个执行；结束后 `state/paradox_progress.json` 记录已通关；再次 dry-run 应不再列出这些。
- [ ] **Step 4:** 失败场景验证：断网/关模拟器时给出明确报错，不盲打。

**验收标准：** 能列出未完成悖论 + 一键打完 + 跳过已完成/未拥有 + 失败不中断整批 + 报告落盘。

---

## Self-Review（写完后自查结论）

- **Spec 覆盖：** 一期对应 spec §7.1（悖论流程）、§5.1（作业站接口）、§6（MaaCore 执行）、§9（配置/状态）、§10（dry-run/execute）、§11（错误处理）。二期 M2/M3 见后续计划。✅
- **类型一致：** `Stage/Operator/ParadoxPlanItem` 在 models 一处定义，Task3/6/8 引用一致；`resolve_copilot` 签名统一为 `(stage_id)->tuple[int,str]|None`。✅
- **Review Focus 已钉测试：** ①Task4 `test_match_filters_out_wrong_stage`；②Task4 `test_get_copilot_parses_string_content`；③Task5 `test_build_paradox_task_object_form`；④Task5 runner 注释 + get_image 说明；⑤Task6 `test_skip_completed`。✅
- **比例：** 计划以签名+断言为主，未贴实现体。✅

---

## Execution Handoff

计划已保存到 `docs/superpowers/plans/2026-12-02-arknights-m1-paradox.md`。请先评审这份计划，再选择执行方式（见对话里的提问）。
