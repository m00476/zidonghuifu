# 客服消息自动回复助手

这是 OZON 客服后台的回复辅助工具。它读取未读会话和订单信息，生成俄语回复，并把处理结果写入本机日志。

## 安全的混合运行方式

程序有浏览器和 API 两种方式。日常默认行为由 `config.yaml` 的 `send.auto_send` 决定：

| 配置 | 默认运行方式 | 实际行为 |
|---|---|---|
| `auto_send: false` | 浏览器 | 打开 ERP 页面，把回复填入输入框；请人工检查后手动发送。|
| `auto_send: true` | API | 不打开浏览器。只有非风险、命中 `high_confidence_intents` 白名单、并且回复内容校验通过的回复才会发送。|

任何时候都可明确指定方式：

```powershell
.\.venv\Scripts\python.exe main.py --browser  # 强制浏览器填草稿，不自动点发送
.\.venv\Scripts\python.exe main.py --api      # 强制 API 方式
```

不要同时使用 `--api` 和 `--browser`。即使强制指定 `--api`，也只有在 `auto_send: true` 且满足上述安全条件时才会真实发送。

ERP 地址如果是 `http://`，只能在受信任的公司内网或公司 VPN 中运行，不要在公共网络使用。

## 安装与启动

在 Windows 中双击 `一键部署.bat`。部署脚本会：

1. 创建项目专用环境 `.venv`。
2. 安装 Python 依赖和浏览器内核。
3. 要求填写 DeepSeek Key、ERP 账号和密码到 `.env`。
4. 强制把首次配置设为 `auto_send: false`。

部署完成后，双击 `运行.bat` 或 `run.bat`。运行脚本只使用 `.venv`；如果 `.venv` 不存在，会提示先完成部署。手动运行也请使用：

```powershell
.\.venv\Scripts\python.exe main.py
```

程序提示已有任务正在运行时，不要再次启动。请等待当前任务结束，避免重复处理或重复发送。

## 自动发送开关

配置在 `config.yaml`：

```yaml
send:
  auto_send: false
```

- `false`：默认且推荐。浏览器会保留在页面上，回复只填入草稿，需人工确认发送。
- `true`：默认改走 API。仅允许白名单意图的非风险会话发送，且空回复、过长回复、语言不符或含禁用短语的回复不会发送。

首次使用请保持 `false`，检查几轮草稿和日志后，再小批量开启 `true`。

## Agent 人工助手

当前已启用影子模式。Agent 只读取已裁剪的会话、订单和物流信息并记录建议，ERP 仍填入原有规则草稿；它不能发送消息、修改订单或处理退款。

```yaml
agent:
  enabled: true
  mode: shadow
send:
  auto_send: false
```

- `shadow`：记录 Agent 判断，ERP 仍填入原有规则草稿。
- `manual`：只有 Agent 草稿通过既有回复校验时才填入输入框，仍须人工点击发送。
- 启用 Agent 时必须保持 `send.auto_send: false`，也不能使用 `--api`。

启用前先进行离线评估：

```powershell
.\.venv\Scripts\python.exe scripts\evaluate_agent.py --limit 20
```

评估结果写入 `data/agent_evaluations/`，不会修改原始日志，也不会发送消息。建议按顺序完成：20 条离线检查、50 条影子观察、100 条人工草稿、500 条指标观察；任何风险会话都继续人工处理。

## 日志、翻译与报告

- `data/logs.xlsx`：处理日志。
- 每次向已有的 `data/logs.xlsx` 写入前，程序会先备份到 `data/backups/`，只保留最新 30 份。备份失败时会停止写入原日志，避免覆盖风险。
- 主程序结束时会自动生成报告，只包含**本次运行新增**的日志记录。
- 每次主程序结束后会生成本地日报 `data/运行日报.md`。日报显示本次运行是否完成、运行方式、处理和风险数量、报告/翻译结果及是否需要人工处理；即使运行异常也会生成。日报不写入客户聊天全文、订单号、账号、密码或密钥。
- 验收使用的历史日报还会记录固定的“影子运行证据”。只有浏览器影子模式、Agent 已启用且 `auto_send=false` 的运行才会被 7 天验收计入；旧日报、API 日报、异常日报或缺少该证据的日报均不会通过验收。
- 历史日报保存在 `data/run_history/`，用于保留每次运行的脱敏验收记录。
- 查看最近一次运行状态：`.\.venv\Scripts\python.exe scripts\status.py`。该命令只显示日报中的状态和统计，不显示客户内容或密钥。
- 手动命令 `scripts/make_report.py N` 生成日志中**最新 N 行**的报告，不代表某一次运行。
- 复核完 Agent 建议后，在 `data/logs.xlsx` 的 `人工结果` 从下拉菜单选择 `采用`、`修改后采用` 或 `未采用`。如选择 `修改后采用` 或 `未采用`，可在 `未采用原因` 下拉菜单选择 `信息不准确`、`语气不合适`、`承诺不合规`、`理解错误`、`内容不完整` 或 `其他`；`人工备注`可选填写。不要修改其他 Agent 列；留空或填写其他内容不会计入统计。

```powershell
.\.venv\Scripts\python.exe scripts\translate_logs.py 50
.\.venv\Scripts\python.exe scripts\make_report.py 50
```

两个脚本都会在控制台显示翻译数量、翻译失败数量；有错误时会逐条显示错误信息。报告写到 `data/发送报告.md`。有 Agent 记录的报告会额外显示三种人工结果的汇总、按意图统计表和“Agent 改进建议”。原因统计只计算意图非空、结果为 `修改后采用` 或 `未采用`、且原因为下拉标准值的记录；原因按次数和占比显示。采纳率 = （采用 + 修改后采用）/（采用 + 修改后采用 + 未采用）；三种结果都未填写时显示 `-`。只有有效审核至少 3 条且采纳率低于 70% 的意图会列为优先改进对象。

### 7 天影子运行验收

运行以下只读检查命令：

```powershell
.\.venv\Scripts\python.exe scripts\check_shadow_acceptance.py
```

通过条件为：历史日报中连续 7 个自然日均有有效日报、没有任何异常或格式无效日报，并且当前配置保持 `agent.enabled: true`、`agent.mode: shadow` 和 `send.auto_send: false`。未满 7 天时显示“未通过”并返回退出码 `1` 是预期结果。该命令不发送消息、不修改文件，也不会切换 Agent 或发送模式。

## 不要分享这些文件

以下内容可能包含密钥、账号、客户信息、截图或登录状态，不要发送给他人，也不要提交到代码仓库：

- `.env`
- `data/`
- `screenshots/`
- `.userdata/`

## 测试

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```
