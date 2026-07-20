# 第一批质量门 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 清除源码明文凭据、锁死调试真实发送入口，并保证 API 初始化失败也写异常日报。

**Architecture:** 调研脚本统一由环境变量提供账号；调试发送脚本以两个独立显式开关作为硬门；`run_loop_api` 将初始化放入异常保护，并沿用现有 best-effort 日报函数。

**Tech Stack:** Python 3, pytest。

---

### Task 1: 凭据与调试发送安全门

**Files:**
- Modify: `_recon/*.py`, `scripts/smoke_send_one.py`
- Create: `tests/test_security_gates.py`

- [ ] **Step 1: 写失败测试**

```python
def test_recon_sources_do_not_embed_password_or_sk_key():
    assert "miejue" not in source_text
    assert "sk-" not in source_text

def test_smoke_send_requires_flag_and_environment(monkeypatch):
    assert allow_smoke_send([]) is False
    monkeypatch.setenv("ALLOW_SMOKE_SEND", "YES")
    assert allow_smoke_send(["--confirm-send"]) is True
```

- [ ] **Step 2: 运行测试确认失败**

Run: `D:\zidonghuifu\.venv\Scripts\python.exe -m pytest tests\test_security_gates.py -q`

Expected: FAIL，因为源码内仍有明文凭据且脚本默认发送。

- [ ] **Step 3: 最小实现**

用 `ERP_USERNAME`、`ERP_PASSWORD` 环境变量替换 `_recon` 中固定凭据；`smoke_send_one.py` 定义 `allow_smoke_send(argv)`，只有 `--confirm-send` 与 `ALLOW_SMOKE_SEND=YES` 同时存在时才设置 `auto_send=True` 并调用发送。

- [ ] **Step 4: 验证并提交**

Run: `D:\zidonghuifu\.venv\Scripts\python.exe -m pytest tests\test_security_gates.py -q`

Commit: `feat: add debug send safety gates`。

### Task 2: API 初始化失败日报

**Files:**
- Modify: `main.py`, `tests/test_main.py`

- [ ] **Step 1: 写失败测试**

```python
def test_api_initialization_failure_writes_error_daily_report(monkeypatch):
    monkeypatch.setattr(config_loader, "resolve_account_credentials", lambda cfg: (_ for _ in ()).throw(RuntimeError("credentials missing")))
    with pytest.raises(RuntimeError, match="credentials missing"):
        main.run_loop_api({"site": {"login_url": "https://example.test"}})
    assert written["status"] == "异常"
    assert written["mode"] == "api"
```

- [ ] **Step 2: 运行测试确认失败**

Run: `D:\zidonghuifu\.venv\Scripts\python.exe -m pytest tests\test_main.py::test_api_initialization_failure_writes_error_daily_report -q`

Expected: FAIL，因为初始化异常发生在现有 `try` 之前。

- [ ] **Step 3: 最小实现**

把凭据读取、URL 解析、`erp_api.login` 和 `ErpApi` 创建纳入 `try/finally`；保留原异常，finally 中调用 `_write_daily_report(status="异常", mode="api", ...)`。

- [ ] **Step 4: 验证与提交**

Run: `D:\zidonghuifu\.venv\Scripts\python.exe -m pytest tests\test_main.py -q`

Commit: `fix: report api initialization failures`。

### Task 3: 完整验证和合并

- [ ] **Step 1: 运行完整验证**

Run: `D:\zidonghuifu\.venv\Scripts\python.exe -m pytest -q` and `D:\zidonghuifu\.venv\Scripts\python.exe -m compileall -q main.py core scripts`.

Expected: 测试通过，编译无输出，安全配置仍为 `True shadow False browser`。

- [ ] **Step 2: 合并并在主目录复验**

Merge `codex/quality-gates-batch1` into `master` and rerun tests.
