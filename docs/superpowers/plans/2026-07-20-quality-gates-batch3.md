# 7 天影子运行验收 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 保存每次脱敏运行日报，并提供不触发外部操作的连续 7 天影子运行验收命令。

**Architecture:** `core/run_history.py` 管理日报文件名、原子写入与固定字段解析；`main.py` 仍写最新日报后再进行尽力归档；`scripts/check_shadow_acceptance.py` 读取归档和配置，输出验收结果并以退出码表示是否通过。

**Tech Stack:** Python 3.12、标准库 `datetime`/`pathlib`、PyYAML、pytest。

---

### Task 1: 历史日报归档模块

**Files:**
- Create: `core/run_history.py`
- Modify: `tests/test_run_report.py`

- [ ] **Step 1: 写入归档测试**

```python
from core.run_history import archive_run_report

def test_archive_run_report_uses_timestamp_and_never_overwrites(tmp_path):
    report = tmp_path / "最新日报.md"
    report.write_text("结果: 完成\n", encoding="utf-8")
    first = archive_run_report(report, tmp_path / "run_history", "2026-07-20 10:01:02")
    second = archive_run_report(report, tmp_path / "run_history", "2026-07-20 10:01:02")
    assert first.name == "2026-07-20_100102.md"
    assert second.name == "2026-07-20_100102_2.md"
    assert first.read_text(encoding="utf-8") == "结果: 完成\n"
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_run_report.py -q`

Expected: FAIL，提示 `core.run_history` 或 `archive_run_report` 尚不存在。

- [ ] **Step 3: 实现最小归档函数**

```python
def archive_run_report(report_path, history_dir, ended_at):
    """Copy a rendered privacy-safe report under a collision-free timestamp name."""
    stamp = datetime.strptime(ended_at, "%Y-%m-%d %H:%M:%S").strftime("%Y-%m-%d_%H%M%S")
    target = history_dir / f"{stamp}.md"
    index = 2
    while target.exists():
        target = history_dir / f"{stamp}_{index}.md"
        index += 1
    target.write_text(report_path.read_text(encoding="utf-8"), encoding="utf-8")
    return target
```

`history_dir` 使用 `Path.mkdir(parents=True, exist_ok=True)`；归档源只能是已经由 `write_run_report` 生成的脱敏 Markdown 文件。

- [ ] **Step 4: 运行测试确认通过**

Run: `python -m pytest tests/test_run_report.py -q`

Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add core/run_history.py tests/test_run_report.py
git commit -m "feat: archive privacy-safe run reports"
```

### Task 2: 主程序归档接入与故障隔离

**Files:**
- Modify: `main.py:18,221-237`
- Modify: `tests/test_main.py`

- [ ] **Step 1: 写入归档接入测试**

```python
def test_daily_report_archives_after_latest_report_write(monkeypatch):
    written = []
    monkeypatch.setattr(main, "write_run_report", lambda path, **kwargs: written.append(path))
    monkeypatch.setattr(main, "archive_run_report", lambda path, history, ended: written.append(history))
    main._write_daily_report(status="完成", mode="browser", started_at="2026-07-20 10:00:00", summary={}, report_result={})
    assert written == [main.RUN_DAILY_REPORT, main.RUN_HISTORY_DIR]
```

另写一条测试让 `archive_run_report` 抛出 `OSError`，断言函数不抛异常且输出“历史日报归档跳过”。

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_main.py -q`

Expected: FAIL，因为 `RUN_HISTORY_DIR` 和归档调用尚不存在。

- [ ] **Step 3: 接入归档**

在 `main.py` 定义 `RUN_HISTORY_DIR = "data/run_history"`，导入 `archive_run_report`。`_write_daily_report` 只在 `write_run_report` 成功后调用：

```python
ended_at = time.strftime("%Y-%m-%d %H:%M:%S")
write_run_report(RUN_DAILY_REPORT, ..., ended_at=ended_at, ...)
try:
    archive_run_report(RUN_DAILY_REPORT, RUN_HISTORY_DIR, ended_at)
except Exception as e:
    print(f"(历史日报归档跳过: {e})")
```

外层现有“日报生成跳过”处理保持不变，确保归档问题不会改变原有运行或异常传播语义。

- [ ] **Step 4: 运行测试确认通过**

Run: `python -m pytest tests/test_main.py tests/test_run_report.py -q`

Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add main.py tests/test_main.py
git commit -m "feat: archive daily run reports"
```

### Task 3: 影子运行验收检查

**Files:**
- Create: `scripts/check_shadow_acceptance.py`
- Create: `tests/test_shadow_acceptance.py`

- [ ] **Step 1: 写入验收测试**

测试向临时 `run_history` 写入 7 个连续日期的日报，并断言 `evaluate(history_dir, config)` 返回 `passed is True`。另覆盖：同日两份只算一天、缺一天不通过、`结果: 异常` 不通过、字段缺失不通过、`agent.mode != "shadow"` 或 `send.auto_send is not False` 不通过。

日报夹具使用固定字段：

```text
结果: 完成
运行模式: browser
开始时间: 2026-07-20 09:00:00
结束时间: 2026-07-20 09:01:00
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_shadow_acceptance.py -q`

Expected: FAIL，因为检查模块尚不存在。

- [ ] **Step 3: 实现纯读取检查器**

实现 `evaluate(history_dir, config)`：读取 `.md` 文件；严格解析四个固定字段；按开始时间日期去重；从最新有效日期向前计算连续天数；检查配置的 `agent.enabled is True`、`agent.mode == "shadow"`、`send.auto_send is False`。返回包含 `passed`、`dates`、`streak_days`、`missing_dates`、`invalid_count`、`config_errors` 的字典。

实现 `main()`：使用项目根目录定位 `data/run_history` 与 `config.yaml`，输出固定的脱敏汇总字段；`passed` 为真返回 `0`，否则返回 `1`。不得导入浏览器、ERP、发送器或 AI 客户端。

- [ ] **Step 4: 运行测试确认通过**

Run: `python -m pytest tests/test_shadow_acceptance.py -q`

Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add scripts/check_shadow_acceptance.py tests/test_shadow_acceptance.py
git commit -m "feat: check seven-day shadow acceptance"
```

### Task 4: 使用说明与回归验证

**Files:**
- Modify: `README.md:80-95`

- [ ] **Step 1: 更新说明**

说明历史日报保存位置、验收命令、通过标准及“未满 7 天返回未通过是预期结果”；明确命令不发送消息，也不切换到人工或自动发送模式。

- [ ] **Step 2: 运行全量验证**

Run: `$env:TMP=(Join-Path (Get-Location) '.tmp'); $env:TEMP=$env:TMP; & '.\\.venv\\Scripts\\python.exe' -m pytest -q`

Expected: 全部测试通过；若因权限无法写 `.pytest_cache` 出现单条警告，记录为环境限制而非功能失败。

- [ ] **Step 3: 静态与安全检查**

Run: `python -m py_compile main.py core/run_history.py scripts/check_shadow_acceptance.py`

Run: `python scripts/check_shadow_acceptance.py`

Expected: 编译成功；当前没有 7 天真实历史时第二个命令显示“未通过”并返回退出码 `1`，且不产生任何外部动作。

- [ ] **Step 4: 提交**

```bash
git add README.md
git commit -m "docs: explain shadow acceptance checks"
```
