# 本地运行日报 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 每次浏览器或 API 运行结束后生成不含敏感内容的 `data/运行日报.md`。

**Architecture:** 新建独立日报模块，接收运行模式、起止时间、运行摘要及报告结果，渲染受控 Markdown。`main.py` 在现有日志和报告完成后调用该模块；异常路径也写日报，但日报写入错误不覆盖原始运行异常。

**Tech Stack:** Python 3, pytest, Markdown。

---

### Task 1: 日报渲染模块

**Files:**
- Create: `core/run_report.py`
- Create: `tests/test_run_report.py`

- [ ] **Step 1: 写失败测试**

```python
def test_write_run_report_renders_counts_without_sensitive_text(tmp_path):
    path = write_run_report(tmp_path / "日报.md", status="完成", mode="browser", started_at="2026-07-20 10:00:00", ended_at="2026-07-20 10:01:00", summary={"processed": 3, "sent": 0, "risk": 1}, report_result={"rows": 3, "translation_failures": 1, "errors": ["api_key=secret"]})
    content = path.read_text(encoding="utf-8")
    assert "处理会话数: 3" in content
    assert "secret" not in content
```

- [ ] **Step 2: 运行失败测试**

Run: `D:\zidonghuifu\.venv\Scripts\python.exe -m pytest tests\test_run_report.py -q`

Expected: FAIL，因为模块尚不存在。

- [ ] **Step 3: 最小实现**

实现 `write_run_report`，只输出数字、固定状态和清理后的错误摘要。不得输出 API Key、密码、客户消息或订单号；无 Agent 数据显示 `-`。

- [ ] **Step 4: 验证和提交**

Run: `D:\zidonghuifu\.venv\Scripts\python.exe -m pytest tests\test_run_report.py -q`

Commit: `feat: add local run daily report`。

### Task 2: 主程序接入和异常日报

**Files:**
- Modify: `main.py`
- Modify: `tests/test_main.py`
- Modify: `README.md`
- Modify: `docs/使用手册.md`

- [ ] **Step 1: 写失败测试**

```python
def test_run_loop_writes_completed_daily_report(monkeypatch, tmp_path):
    monkeypatch.setattr(main, "RUN_REPORT_MD", tmp_path / "日报.md")
    main.run_loop(cfg)
    assert "结果: 完成" in (tmp_path / "日报.md").read_text(encoding="utf-8")
```

- [ ] **Step 2: 运行失败测试**

Run: `D:\zidonghuifu\.venv\Scripts\python.exe -m pytest tests\test_main.py::test_run_loop_writes_completed_daily_report -q`

Expected: FAIL，因为主程序尚未写日报。

- [ ] **Step 3: 最小接入**

在 `run_loop`、`run_loop_api` 记录开始/结束时间和模式；现有 `_auto_report` 返回报告结果供日报使用。正常结束写“完成”，异常结束写“异常”；日报写入失败仅打印错误。

- [ ] **Step 4: 文档、测试与提交**

Run: `D:\zidonghuifu\.venv\Scripts\python.exe -m pytest tests\test_main.py tests\test_run_report.py -q`

更新 README 和使用手册说明日报位置。Commit: `feat: write daily run report`。

### Task 3: 完整验证与合并

- [ ] **Step 1: 完整验证**

Run: `D:\zidonghuifu\.venv\Scripts\python.exe -m pytest -q` and `D:\zidonghuifu\.venv\Scripts\python.exe -m compileall -q main.py core scripts`.

Expected: 测试通过，编译无输出，安全检查为 `True shadow False browser`。

- [ ] **Step 2: 主目录合并后复验**

Merge `codex/run-daily-report` into `master` and rerun the full tests.
