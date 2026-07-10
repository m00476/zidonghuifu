# Safety and Reliability Hardening Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make automatic replies fail closed, make manual-review mode behave as documented, prevent private runtime data from entering distribution packages, and make reports and batch processing observable and repeatable.

**Architecture:** Keep the existing browser and ERP API paths, but add small shared policy helpers for mode selection, reply validation, pagination, run locking, batch logging, and report diagnostics. Preserve existing public functions where practical, and change callers only where a richer report result is required.

**Tech Stack:** Python 3.12, pytest, requests, openpyxl, Playwright, PowerShell, Windows batch files.

---

## File Map

- Create `core/run_lock.py`: single-instance lock with stale-PID recovery.
- Create `tests/test_run_mode.py`, `tests/test_run_lock.py`, `tests/test_report.py`: focused behavior tests.
- Modify `core/store_navigator.py`: risk-first routing, reply validation gate, API pagination.
- Modify `core/sender.py`: fail-closed reply validation.
- Modify `core/logger.py`: batch append and row-count helper.
- Modify `core/report.py`: run-scoped rows and translation diagnostics.
- Modify `main.py`: automatic mode selection, run lock, buffered logs, run-scoped report.
- Modify `config.yaml`: remove `other` from automatic send and add reply validation limits.
- Modify `scripts/make_report.py`, `scripts/translate_logs.py`: project-root paths and visible diagnostics.
- Modify `.gitignore`, `打包.ps1`: exclude and verify private runtime artifacts.
- Modify `setup.ps1`, `run.bat`, `运行.bat`, `requirements.txt`: project virtual environment.
- Modify `README.md`, `docs/部署手册.md`: describe actual behavior and security boundary.

### Task 1: Bootstrap a Reproducible Test Interpreter

**Files:**
- Modify: `requirements.txt`
- Modify: `setup.ps1`
- Test: `tests/test_deploy_script.py`

- [ ] **Step 1: Add failing deployment assertions**

```python
def test_setup_uses_project_virtual_environment():
    text = Path("setup.ps1").read_text(encoding="utf-8")
    assert '.venv\\Scripts\\python.exe' in text
    assert '-m venv' in text

def test_run_scripts_require_project_virtual_environment():
    for name in ("run.bat", "运行.bat"):
        text = Path(name).read_text(encoding="utf-8")
        assert '.venv\\Scripts\\python.exe' in text
```

- [ ] **Step 2: Verify the test fails with the known system interpreter**

Run: `C:\Users\aibp\AppData\Local\Programs\Python\Python312\python.exe -m pytest tests/test_deploy_script.py -v`

Expected: FAIL because setup and run scripts still invoke bare `python`.

- [ ] **Step 3: Update deployment scripts and direct dependency pins**

Use this PowerShell flow in `setup.ps1` after validating the base interpreter:

```powershell
$venvPython = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (!(Test-Path $venvPython)) {
    & $basePython -m venv (Join-Path $PSScriptRoot ".venv")
}
& $venvPython -m pip install -r requirements.txt
& $venvPython -m playwright install chromium
```

Use `"%~dp0.venv\Scripts\python.exe" main.py` in both batch files and exit with a Chinese deployment prompt when that file is missing. Replace `requirements.txt` with these direct dependency pins, then adjust a pin only if installation proves it incompatible with Python 3.12 and record that adjustment in the same commit:

```text
playwright==1.59.0
ddddocr==1.5.6
beautifulsoup4==4.13.4
lxml==5.4.0
openpyxl==3.1.5
PyYAML==6.0.2
requests==2.32.4
python-dotenv==1.1.1
pytest==8.4.1
```

- [ ] **Step 4: Create the environment and run the focused test**

Run: `C:\Users\aibp\AppData\Local\Programs\Python\Python312\python.exe -m venv .venv`

Run: `.venv\Scripts\python.exe -m pip install -r requirements.txt`

Run: `.venv\Scripts\python.exe -m pytest tests/test_deploy_script.py -v`

Expected: PASS.

- [ ] **Step 5: Commit the deployment foundation**

```powershell
git add requirements.txt setup.ps1 run.bat 运行.bat tests/test_deploy_script.py
git commit -m "build: use project virtual environment"
```

### Task 2: Put Risk Detection Before Every Reply Intent

**Files:**
- Modify: `core/store_navigator.py`
- Modify: `config.yaml`
- Test: `tests/test_risk.py`
- Test: `tests/test_sender_logic.py`

- [ ] **Step 1: Add failing risk-order and allow-list tests**

```python
def test_wrong_product_risk_is_not_routed_to_fixed_reply():
    cfg = load_config("config.yaml")
    intent, matched = _determine_reply("Мне прислали не тот товар", {}, cfg)
    assert intent == "risk"
    assert "не тот товар" in matched

def test_risk_wins_over_product_skip():
    cfg = load_config("config.yaml")
    intent, _ = _determine_reply("Товар поврежден, есть другой цвет?", {}, cfg)
    assert intent == "risk"

def test_other_is_not_in_automatic_send_allow_list():
    cfg = load_config("config.yaml")
    assert "other" not in cfg["high_confidence_intents"]
    assert should_auto_send(False, "other", cfg) is False
```

- [ ] **Step 2: Run and confirm the safety tests fail**

Run: `.venv\Scripts\python.exe -m pytest tests/test_risk.py tests/test_sender_logic.py -v`

Expected: FAIL because special intents currently run before risk detection and `other` is allowed.

- [ ] **Step 3: Move the risk gate and narrow configuration**

Place this block immediately after the docstring and before product-skip or fixed-intent checks in `_determine_reply`:

```python
hit, matched = risk_mod.detect_risk(text, cfg["risk_keywords"])
if hit:
    return "risk", ",".join(matched)
```

Delete the later duplicate block and remove `other` from `high_confidence_intents` in `config.yaml`.

- [ ] **Step 4: Run focused and full tests**

Run: `.venv\Scripts\python.exe -m pytest tests/test_risk.py tests/test_sender_logic.py -v`

Run: `.venv\Scripts\python.exe -m pytest -q`

Expected: all tests PASS.

- [ ] **Step 5: Commit the risk-first policy**

```powershell
git add core/store_navigator.py config.yaml tests/test_risk.py tests/test_sender_logic.py
git commit -m "fix: make risk screening take priority"
```

### Task 3: Validate Replies Before Automatic Sending

**Files:**
- Modify: `core/sender.py`
- Modify: `core/store_navigator.py`
- Modify: `config.yaml`
- Test: `tests/test_sender_logic.py`
- Test: `tests/test_process_api.py`

- [ ] **Step 1: Add failing reply-validation tests**

```python
def test_validate_reply_rejects_empty_and_non_russian_text():
    cfg = {"reply_language": "ru", "send": {"max_reply_chars": 1200,
           "blocked_reply_phrases": ["ignore previous"]}}
    assert validate_reply("", cfg)[0] is False
    assert validate_reply("This is only English", cfg)[0] is False

def test_validate_reply_accepts_normal_russian_text():
    cfg = {"reply_language": "ru", "send": {"max_reply_chars": 1200,
           "blocked_reply_phrases": []}}
    assert validate_reply("Здравствуйте! Ваш заказ в пути.", cfg) == (True, "")
```

Add an API-process test where a high-confidence intent returns invalid text and assert `send_message` is not called and state starts with `需要人工处理(回复校验失败:`.

- [ ] **Step 2: Run and confirm missing validation fails**

Run: `.venv\Scripts\python.exe -m pytest tests/test_sender_logic.py tests/test_process_api.py -v`

Expected: FAIL because `validate_reply` does not exist.

- [ ] **Step 3: Implement the minimal fail-closed validator**

```python
_CYRILLIC_RE = re.compile(r"[\u0400-\u04ff]")

def validate_reply(reply: str, cfg: dict) -> tuple[bool, str]:
    text = (reply or "").strip()
    if not text:
        return False, "回复为空"
    send_cfg = cfg.get("send", {})
    if len(text) > int(send_cfg.get("max_reply_chars", 1200)):
        return False, "回复过长"
    if cfg.get("reply_language") == "ru" and not _CYRILLIC_RE.search(text):
        return False, "回复不是俄语"
    low = text.lower()
    for phrase in send_cfg.get("blocked_reply_phrases", []):
        if phrase.lower() in low:
            return False, f"命中输出拦截词:{phrase}"
    return True, ""
```

Call the validator immediately before each browser/API automatic-send branch. On failure, mark risk, set the manual-handling state, log, and continue without sending. Add `max_reply_chars: 1200` and a short blocked-phrase list to `config.yaml`.

- [ ] **Step 4: Run focused and full tests**

Run: `.venv\Scripts\python.exe -m pytest tests/test_sender_logic.py tests/test_process_api.py -v`

Run: `.venv\Scripts\python.exe -m pytest -q`

Expected: all tests PASS.

- [ ] **Step 5: Commit reply validation**

```powershell
git add core/sender.py core/store_navigator.py config.yaml tests/test_sender_logic.py tests/test_process_api.py
git commit -m "fix: validate replies before automatic send"
```

### Task 4: Select the Correct Mode and Prevent Duplicate Runs

**Files:**
- Create: `core/run_lock.py`
- Create: `tests/test_run_mode.py`
- Create: `tests/test_run_lock.py`
- Modify: `main.py`
- Modify: `run.bat`
- Modify: `运行.bat`

- [ ] **Step 1: Add failing mode-selection tests**

```python
def test_default_mode_uses_browser_for_manual_review():
    assert select_run_mode([], {"send": {"auto_send": False}}) == "browser"

def test_default_mode_uses_api_for_automatic_send():
    assert select_run_mode([], {"send": {"auto_send": True}}) == "api"

def test_explicit_mode_overrides_configuration():
    assert select_run_mode(["--api"], {"send": {"auto_send": False}}) == "api"
    assert select_run_mode(["--browser"], {"send": {"auto_send": True}}) == "browser"
```

Add lock tests using `tmp_path`: first acquire succeeds, second raises `RuntimeError`, release removes the file, and a lock containing an impossible PID is replaced.

- [ ] **Step 2: Run and confirm both new test files fail**

Run: `.venv\Scripts\python.exe -m pytest tests/test_run_mode.py tests/test_run_lock.py -v`

Expected: collection FAIL because the functions and module do not exist.

- [ ] **Step 3: Implement mode selection and lock lifecycle**

```python
def select_run_mode(argv: list[str], cfg: dict) -> str:
    if "--api" in argv:
        return "api"
    if "--browser" in argv:
        return "browser"
    return "api" if cfg["send"]["auto_send"] else "browser"
```

Implement `RunLock(path)` with atomic `os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)`, store `os.getpid()`, use `psutil`-free Windows-compatible PID existence checking via `os.kill(pid, 0)`, recover only stale locks, and always release in `__exit__`. Wrap the chosen run in `with RunLock(Path("data/.run.lock")):`. Print an HTTP warning when the configured login URL starts with `http://`.

Change batch files to call `main.py` without forcing `--api`.

- [ ] **Step 4: Run focused and full tests**

Run: `.venv\Scripts\python.exe -m pytest tests/test_run_mode.py tests/test_run_lock.py -v`

Run: `.venv\Scripts\python.exe -m pytest -q`

Expected: all tests PASS.

- [ ] **Step 5: Commit mode and locking changes**

```powershell
git add core/run_lock.py main.py run.bat 运行.bat tests/test_run_mode.py tests/test_run_lock.py
git commit -m "feat: select safe run mode and prevent duplicate runs"
```

### Task 5: Paginate ERP Conversations

**Files:**
- Modify: `core/store_navigator.py`
- Modify: `config.yaml`
- Test: `tests/test_process_api.py`

- [ ] **Step 1: Add a failing multi-page API test**

```python
def test_process_all_api_reads_all_conversation_pages():
    api = PagedFakeApi({1: [{"chat_id": "c1"}, {"chat_id": "c2"}],
                        2: [{"chat_id": "c3"}], 3: []})
    cfg = make_cfg(page_size=2, max_convs=10)
    records = []
    summary = process_all_api(api, cfg, records.append)
    assert [r["conversation_id"] for r in records] == ["c1", "c2", "c3"]
    assert api.requested_pages == [1, 2]
    assert summary["convs"] == 3
```

- [ ] **Step 2: Run and confirm only page one is read**

Run: `.venv\Scripts\python.exe -m pytest tests/test_process_api.py::test_process_all_api_reads_all_conversation_pages -v`

Expected: FAIL with only `c1` and `c2` processed.

- [ ] **Step 3: Implement bounded pagination**

```python
def _iter_api_conversations(api, shop, find_type, page_size):
    page = 1
    while True:
        batch = api.list_conversations(shop, find_type, page=page, size=page_size)
        if not batch:
            return
        yield from batch
        if len(batch) < page_size:
            return
        page += 1
```

Use the iterator in `process_all_api`, retaining the existing global `max_convs_per_run` guard and processed-ID deduplication. Add `conv_page_size: 50` to `config.yaml`.

- [ ] **Step 4: Run focused and full tests**

Run: `.venv\Scripts\python.exe -m pytest tests/test_process_api.py -v`

Run: `.venv\Scripts\python.exe -m pytest -q`

Expected: all tests PASS.

- [ ] **Step 5: Commit pagination**

```powershell
git add core/store_navigator.py config.yaml tests/test_process_api.py
git commit -m "fix: paginate ERP conversations"
```

### Task 6: Batch Excel Logging and Scope Reports to One Run

**Files:**
- Modify: `core/logger.py`
- Modify: `core/report.py`
- Modify: `main.py`
- Create: `tests/test_report.py`
- Modify: `tests/test_logger.py`

- [ ] **Step 1: Add failing batch and report-scope tests**

```python
def test_log_records_appends_multiple_rows_in_one_call(tmp_path):
    path = tmp_path / "logs.xlsx"
    log_records(str(path), [record("c1"), record("c2")])
    ws = load_workbook(path).active
    assert ws.max_row == 3

def test_generate_report_can_start_at_a_specific_excel_row(tmp_path):
    path = make_log(tmp_path, [record("old"), record("new1"), record("new2")])
    result = generate_report(log_xlsx=str(path), out_md=str(tmp_path / "r.md"),
                             start_row=3, do_translate=False)
    assert result["rows"] == 2
    text = Path(result["path"]).read_text(encoding="utf-8")
    assert "new1" in text and "new2" in text and "old" not in text
```

- [ ] **Step 2: Run and confirm the new APIs are missing**

Run: `.venv\Scripts\python.exe -m pytest tests/test_logger.py tests/test_report.py -v`

Expected: FAIL because `log_records` and `start_row` are not implemented.

- [ ] **Step 3: Implement one-load batch append and structured report result**

```python
def log_records(xlsx_path: str, records: list[dict]) -> None:
    if not records:
        return
    path = Path(xlsx_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    wb, ws = _open_log_workbook(path)
    for record in records:
        ws.append([record.get(k) for k in _FIELD_ORDER])
    wb.save(path)

def log_record(xlsx_path: str, record: dict) -> None:
    log_records(xlsx_path, [record])
```

Add `log_last_row(path) -> int`, returning `1` for a missing workbook. Extend `generate_report` with `start_row: int | None`, preserve `n` for manual reports, and return `{"path": out_md, "rows": len(rows), "translated": count, "translation_failures": count, "errors": errors}`.

In both main loops, capture `report_start = log_last_row(LOG_XLSX) + 1`, pass `records.append` to the processor, flush with `log_records` in `finally`, and call `_auto_report(summary, report_start)` only after the flush.

- [ ] **Step 4: Run focused and full tests**

Run: `.venv\Scripts\python.exe -m pytest tests/test_logger.py tests/test_report.py -v`

Run: `.venv\Scripts\python.exe -m pytest -q`

Expected: all tests PASS.

- [ ] **Step 5: Commit logging and report scope**

```powershell
git add core/logger.py core/report.py main.py tests/test_logger.py tests/test_report.py
git commit -m "feat: batch logs and report only the current run"
```

### Task 7: Surface Translation Failures and Fix Script Paths

**Files:**
- Modify: `core/report.py`
- Modify: `core/ai_reply.py`
- Modify: `scripts/make_report.py`
- Modify: `scripts/translate_logs.py`
- Modify: `tests/test_report.py`
- Modify: `tests/test_ai_reply_generate.py`

- [ ] **Step 1: Add failing diagnostic tests**

```python
def test_report_counts_translation_failures(monkeypatch, tmp_path):
    path = make_log(tmp_path, [record("c1", customer_msg="Привет")])
    monkeypatch.setattr(ai_reply, "translate_text",
                        lambda *_: (_ for _ in ()).throw(RuntimeError("API timeout")))
    result = generate_report(log_xlsx=str(path), out_md=str(tmp_path / "r.md"))
    assert result["translation_failures"] == 1
    assert result["errors"] == ["API timeout"]
```

Add a DeepSeek malformed-JSON test and assert `generate_reply` raises `RuntimeError` beginning with `DeepSeek 返回格式异常:` rather than leaking `KeyError`.

- [ ] **Step 2: Run and confirm failures are currently swallowed**

Run: `.venv\Scripts\python.exe -m pytest tests/test_report.py tests/test_ai_reply_generate.py -v`

Expected: FAIL because report exceptions are discarded and response-shape errors are not normalized.

- [ ] **Step 3: Record safe error summaries and root-relative paths**

Catch response decoding/shape errors in `generate_reply` and `translate_text` and raise a sanitized `RuntimeError` without response bodies or keys. In `generate_report`, count each failed untranslated cell and deduplicate sanitized error messages.

Use this base in both scripts:

```python
PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")
log_path = PROJECT_ROOT / "data" / "logs.xlsx"
config_path = PROJECT_ROOT / "config.yaml"
```

Print rows, translated cells, failed cells, and each error summary after report generation.

- [ ] **Step 4: Run scripts from both root and scripts directories**

Run: `.venv\Scripts\python.exe -m pytest tests/test_report.py tests/test_ai_reply_generate.py -v`

Run from root: `.venv\Scripts\python.exe scripts\make_report.py 1 --no-translate`

Run from `scripts`: `..\.venv\Scripts\python.exe make_report.py 1 --no-translate`

Expected: tests PASS and both commands find the same `data\logs.xlsx`.

- [ ] **Step 5: Commit diagnostics and path fixes**

```powershell
git add core/report.py core/ai_reply.py scripts/make_report.py scripts/translate_logs.py tests/test_report.py tests/test_ai_reply_generate.py
git commit -m "fix: expose translation failures and resolve project paths"
```

### Task 8: Exclude Private Runtime Data from Packages

**Files:**
- Modify: `.gitignore`
- Modify: `打包.ps1`
- Modify: `tests/test_deploy_script.py`

- [ ] **Step 1: Add failing privacy assertions**

```python
def test_packaging_excludes_generated_reports_and_runtime_data():
    text = Path("打包.ps1").read_text(encoding="utf-8")
    assert '"$src\\data"' in text
    assert "发送报告" in text
    ignore = Path(".gitignore").read_text(encoding="utf-8")
    assert "data/*.md" in ignore
```

- [ ] **Step 2: Run and confirm report privacy is not covered**

Run: `.venv\Scripts\python.exe -m pytest tests/test_deploy_script.py -v`

Expected: FAIL because generated Markdown reports are not excluded.

- [ ] **Step 3: Exclude data and validate ZIP contents**

Add `data/*.md` and `data/.run.lock` to `.gitignore`. Add `"$src\data"` to robocopy `/XD`. After `Compress-Archive`, inspect entries:

```powershell
Add-Type -AssemblyName System.IO.Compression.FileSystem
$archive = [IO.Compression.ZipFile]::OpenRead($zip)
try {
    $unsafe = $archive.Entries.FullName | Where-Object {
        $_ -match '(^|/)(\.env|logs\.xlsx|发送报告.*\.md)$' -or
        $_ -match '(^|/)(\.userdata|screenshots|data)/'
    }
    if ($unsafe) { throw "分发包包含私密运行文件: $($unsafe -join ', ')" }
} finally {
    $archive.Dispose()
}
```

If validation throws, remove only the just-created `$zip` and report failure.

- [ ] **Step 4: Generate and inspect a fresh package**

Run: `powershell -ExecutionPolicy Bypass -File .\打包.ps1`

Run: `tar -tf (Get-ChildItem .\dist\*.zip | Sort-Object LastWriteTime -Descending | Select-Object -First 1).FullName`

Expected: no `.env`, `data`, screenshots, logs, report, `.userdata`, `.git`, or `_recon` entries.

- [ ] **Step 5: Commit packaging privacy**

```powershell
git add .gitignore 打包.ps1 tests/test_deploy_script.py
git commit -m "fix: exclude private runtime data from packages"
```

### Task 9: Synchronize Documentation and Run Final Verification

**Files:**
- Modify: `README.md`
- Modify: `docs/部署手册.md`
- Modify: `docs/使用手册.md`

- [ ] **Step 1: Update user-facing behavior descriptions**

Document these exact operational rules:

```text
默认 auto_send=false：打开浏览器，生成回复并填入输入框，人工确认后发送。
auto_send=true：使用 API 自动处理，但 only high_confidence_intents 中的场景可自动发送。
--api/--browser：仅用于显式覆盖默认模式。
HTTP ERP 地址：只允许在可信公司内网或 VPN 中使用。
报告：自动报告仅包含本次运行；手动 make_report.py N 表示最近 N 行。
翻译：终端显示成功数、失败数和失败原因摘要。
```

Explain that `.venv` is created by `一键部署.bat`, and that users must not copy `.env`, `data`, screenshots, or browser profiles.

- [ ] **Step 2: Run the full automated test suite**

Run: `.venv\Scripts\python.exe -m pytest -q`

Expected: zero failures.

- [ ] **Step 3: Run static and syntax checks**

Run: `.venv\Scripts\python.exe -m compileall -q main.py core scripts`

Run: `git diff --check`

Run: `rg -n "python main.py --api|只填不发|data/发送报告.md|auto_send" README.md docs setup.ps1 run.bat 运行.bat`

Expected: compilation and diff checks exit 0; documentation matches the new mode behavior.

- [ ] **Step 4: Perform a no-send smoke check**

Keep `send.auto_send: false`. Run: `.venv\Scripts\python.exe main.py --browser` only when ERP/VPN access is available, confirm a reply is filled but not sent, then close the browser normally.

Expected: one reply is visible in the ERP input box, `是否已发送` remains false, and no customer receives a message.

- [ ] **Step 5: Commit documentation and final integration**

```powershell
git add README.md docs/部署手册.md docs/使用手册.md
git commit -m "docs: explain safe hybrid operation"
```

- [ ] **Step 6: Inspect final repository state**

Run: `git status --short`

Expected: only the pre-existing untracked `data/发送报告.md` may remain; no runtime data is staged or committed.
