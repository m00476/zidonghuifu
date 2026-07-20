# 第二批质量门 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 提供最近运行状态总览，并在正式日志写入前创建可控数量的本地备份。

**Architecture:** `scripts/status.py` 只解析日报固定字段。`core.logger` 只在默认 `data/logs.xlsx` 已存在且即将写入时调用备份辅助函数；备份成功后才加载并保存工作簿。

**Tech Stack:** Python 3, openpyxl, pytest。

---

### Task 1: 只读状态总览

**Files:**
- Create: `scripts/status.py`
- Create: `tests/test_status.py`

- [ ] **Step 1: 写失败测试**

```python
def test_status_prints_selected_daily_report_fields(tmp_path, capsys):
    report = tmp_path / "运行日报.md"
    report.write_text("结果: 完成\n运行模式: browser\n结束时间: now\n处理会话数: 3\n风险会话数: 1\n", encoding="utf-8")
    status.main(report)
    assert "处理会话数: 3" in capsys.readouterr().out
```

- [ ] **Step 2: 运行失败测试**

Run: `D:\zidonghuifu\.venv\Scripts\python.exe -m pytest tests\test_status.py -q`

Expected: FAIL，因为命令尚不存在。

- [ ] **Step 3: 最小实现与提交**

实现固定字段白名单解析；日报不存在时输出“尚无运行日报”并返回。不得输出其他行。

Run: `D:\zidonghuifu\.venv\Scripts\python.exe -m pytest tests\test_status.py -q`

Commit: `feat: add local run status command`。

### Task 2: logs.xlsx 自动备份

**Files:**
- Modify: `core/logger.py`
- Modify: `tests/test_logger.py`
- Modify: `README.md`, `docs/使用手册.md`

- [ ] **Step 1: 写失败测试**

```python
def test_default_log_write_creates_backup_and_keeps_30_newest(tmp_path, monkeypatch):
    # 把默认日志路径重定向到 tmp_path/data/logs.xlsx，预建 30 个旧备份。
    log_record(default_log_path, {"time": "new"})
    assert len(list((tmp_path / "data/backups").glob("logs_*.xlsx"))) == 30
```

- [ ] **Step 2: 运行失败测试**

Run: `D:\zidonghuifu\.venv\Scripts\python.exe -m pytest tests\test_logger.py::test_default_log_write_creates_backup_and_keeps_30_newest -q`

Expected: FAIL，因为尚无备份。

- [ ] **Step 3: 最小实现**

实现 `_backup_default_log(path)`：只匹配默认 `data/logs.xlsx`，使用 `shutil.copy2` 写 `data/backups/logs_YYYYMMDD_HHMMSS_ffffff.xlsx`，成功后删除最旧备份直至剩 30 个。复制失败直接抛出，禁止写入原日志。

- [ ] **Step 4: 测试、文档与提交**

Run: `D:\zidonghuifu\.venv\Scripts\python.exe -m pytest tests\test_logger.py -q`

更新使用说明，Commit: `feat: backup default customer service logs`。

### Task 3: 完整验证与合并

- [ ] **Step 1: 完整测试和编译**

Run: `D:\zidonghuifu\.venv\Scripts\python.exe -m pytest -q` and `D:\zidonghuifu\.venv\Scripts\python.exe -m compileall -q main.py core scripts`.

Expected: 测试通过，配置仍为 `True shadow False browser`。

- [ ] **Step 2: 合并与主目录复验**

Merge `codex/quality-gates-batch2` into `master` and rerun tests.
