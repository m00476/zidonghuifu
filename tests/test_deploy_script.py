from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_one_click_deploy_entry_exists():
    bat = ROOT / "一键部署.bat"
    assert bat.exists()
    text = bat.read_text(encoding="utf-8")
    assert "setup.ps1" in text
    assert "ExecutionPolicy Bypass" in text


def test_setup_collects_all_required_env_values():
    text = (ROOT / "setup.ps1").read_text(encoding="utf-8")
    assert "DEEPSEEK_API_KEY" in text
    assert "ERP_USERNAME" in text
    assert "ERP_PASSWORD" in text
    assert "auto_send: false" in text


def test_setup_uses_project_virtual_environment():
    text = (ROOT / "setup.ps1").read_text(encoding="utf-8")
    lines = [line.strip() for line in text.splitlines()]

    assert '$venvPython = Join-Path $PSScriptRoot ".venv\\Scripts\\python.exe"' in lines
    assert [line for line in lines if "-m venv" in line] == [
        '& $basePython @basePythonArgs -m venv (Join-Path $PSScriptRoot ".venv")'
    ]
    assert "& $venvPython -m pip" in text
    assert "& $venvPython -m playwright install chromium" in text
    assert "& $venvPython -c $importCheck" in text


def test_setup_falls_back_across_all_python_candidates():
    text = (ROOT / "setup.ps1").read_text(encoding="utf-8")
    lines = [line.strip() for line in text.splitlines()]

    assert "$pythonCommands = @(Get-Command python.exe -CommandType Application -All -ErrorAction SilentlyContinue)" in lines
    assert "$pyCommands = @(Get-Command py.exe -CommandType Application -All -ErrorAction SilentlyContinue)" in lines
    assert '$pythonCandidates += [PSCustomObject]@{ Path = $command.Source; Args = @() }' in lines
    assert '$pythonCandidates += [PSCustomObject]@{ Path = $command.Source; Args = @("-3") }' in lines
    assert "foreach ($candidate in $pythonCandidates) {" in lines


def test_setup_requires_python_310_before_selecting_candidate():
    text = (ROOT / "setup.ps1").read_text(encoding="utf-8")
    lines = [line.strip() for line in text.splitlines()]
    version_probe = '& $candidatePath @candidateArgs -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)"'

    assert version_probe in lines
    assert "if ($LASTEXITCODE -eq 0) {" in lines
    assert "$basePython = $candidatePath" in lines
    assert "break" in lines
    assert 'Write-Host "[错误] 未找到可用的 Python 3.10 或更高版本。" -ForegroundColor Red' in lines

    assert lines.index(version_probe) < lines.index("$basePython = $candidatePath")


def test_setup_validates_existing_project_virtual_environment_version_before_pip():
    text = (ROOT / "setup.ps1").read_text(encoding="utf-8")
    lines = [line.strip() for line in text.splitlines()]
    venv_probe = '& $venvPython -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)"'
    venv_failure = 'throw "project virtual environment must be Python 3.10+ and executable"'
    pip_install = "Write-Host \"[2/6] Installing Python dependencies...\" -ForegroundColor Green"

    assert venv_probe in lines
    assert venv_failure in lines
    assert lines.index(venv_probe) < lines.index(venv_failure)
    assert lines.index(venv_failure) < lines.index(pip_install)


def test_run_scripts_require_project_virtual_environment():
    expected_command = '"%~dp0.venv\\Scripts\\python.exe" main.py'
    bare_python_prefixes = ("python ", "python.exe ", "py ", "py.exe ")

    for name in ("run.bat", "运行.bat"):
        text = (ROOT / name).read_text(encoding="utf-8")
        lines = [line.strip() for line in text.splitlines()]

        assert [line for line in lines if "main.py" in line.lower()] == [expected_command]
        assert not any(line.lower().startswith(bare_python_prefixes) for line in lines)
        assert "--api" not in text


def test_run_scripts_exit_with_setup_prompt_when_venv_is_missing():
    expected_block = [
        'if not exist "%~dp0.venv\\Scripts\\python.exe" (',
        "echo [错误] 未找到项目运行环境。",
        "echo 请先双击运行“一键部署.bat”完成安装。",
        "pause",
        "exit /b 1",
        ")",
    ]

    for name in ("run.bat", "运行.bat"):
        lines = [
            line.strip()
            for line in (ROOT / name).read_text(encoding="utf-8").splitlines()
        ]
        start = lines.index(expected_block[0])
        assert lines[start : start + len(expected_block)] == expected_block


def test_package_excludes_entire_private_runtime_data_directory():
    text = (ROOT / "打包.ps1").read_text(encoding="utf-8")

    assert '"$src\\data"' in text
    assert '"$src\\.worktrees"' in text
    assert '"logs.xlsx"' not in text


def test_setup_creates_private_runtime_data_directory():
    text = (ROOT / "setup.ps1").read_text(encoding="utf-8")

    assert 'New-Item -ItemType Directory -Force -Path "data", "screenshots"' in text


def test_package_validates_zip_entries_for_private_runtime_artifacts():
    text = (ROOT / "打包.ps1").read_text(encoding="utf-8")

    assert "[System.IO.Compression.ZipFile]::OpenRead($zip)" in text
    assert "$archive.Entries" in text
    assert "Remove-Item -LiteralPath $zip -Force" in text
    for private_entry in (
        ".env",
        "logs\\.xlsx",
        "\\.md",
        "data/",
        "screenshots/",
        ".userdata/",
        "\\.worktrees/",
        ".git/",
        "_recon/",
    ):
        assert private_entry in text
