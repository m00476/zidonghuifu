# 客服消息自动回复助手

这是一个用于 OZON 客服后台的自动化辅助工具。程序读取未读会话和订单信息，判断客户问题类型，生成或套用俄语回复，按配置自动发送或留待人工确认。支持两种运行模式：**API 版（直连 ERP 后端接口，推荐）** 和浏览器版（Playwright 驱动页面，兜底）。

## 主要能力

- 自动登录 ERP 客服后台，并识别图形验证码。
- 按店铺未读数优先处理未读会话。
- 读取客户最后一条消息、订单状态、商品信息和物流信息。
- 命中退款、投诉、纠纷等高风险内容时停止自动回复，交给人工处理。
- 对常见场景使用固定话术，例如感谢、催件、取消订单、改地址、错发漏发等。
- 对需要自由表达的场景调用 DeepSeek 生成回复。
- 将处理结果写入 `data/logs.xlsx`，异常和关键步骤截图保存到 `screenshots/`。

## 安装

```powershell
cd D:\zidonghuifu
pip install -r requirements.txt
copy .env.example .env
```

编辑 `.env`，填入：

```env
DEEPSEEK_API_KEY=sk-your-key-here
ERP_USERNAME=your-erp-username
ERP_PASSWORD=your-erp-password
```

`.env` 已加入 `.gitignore`，不会提交到代码仓库。

## 运行

有两种模式，判断逻辑（风险/意图/固定话术/DeepSeek/多订单匹配）完全一致：

```powershell
python main.py --api     # 【推荐】API 版：直接调 ERP 后端接口，不开浏览器，更快更稳
python main.py           # Playwright 版：驱动浏览器操作页面（兜底/对比用）
```

两种模式都会执行多店铺循环：

1. 登录 ERP（API 版自动登录拿 token，浏览器版打开网页登录）。
2. 读取有未读消息的店铺，按未读数优先。
3. 逐个处理未读会话：读客户消息 + 订单信息。
4. 判断风险和意图，生成或选择回复。
5. 按配置决定是否自动发送，并做发送后验证。
6. 记录日志到 `data/logs.xlsx`。

**两种模式的区别（行为一致，实现不同）：**

| | API 版 `--api` | 浏览器版 |
|---|---|---|
| 速度 | 快（无页面渲染） | 慢 |
| 稳定性 | 高（接口直连，不受页面改版影响） | 受页面选择器影响 |
| 依赖 | 无需浏览器 | 需要 Playwright + 浏览器内核 |

日常优先用 `--api`；若接口异常可临时回退到浏览器版。

## 自动发送开关

配置在 `config.yaml`：

```yaml
send:
  auto_send: false
```

- `false`：只填入回复，不自动发送，适合日常人工确认和测试。
- `true`：符合放行条件时自动点击发送，并做发送后验证。

建议先保持 `false` 跑几轮，确认回复质量后再小批量开启 `true`。

## 设置最大回复数量

控制单次运行最多自动发送多少条，在 `config.yaml`：

```yaml
send:
  max_sends_per_run: 50    # 单次运行最多发送条数，到此数停止发送（后续只生成不发）
loop:
  max_convs_per_run: 100   # 单次最多处理多少会话（含不发的）；要 ≥ max_sends_per_run
  max_stores_per_run: 20   # 单次最多处理多少店铺（按未读数降序）
```

想多发就调大 `max_sends_per_run`（如 200），并把 `max_convs_per_run` 调到更大（如 300+），否则会话还没轮到就被会话上限截断。

## 复盘：补中文翻译

日志里「客户消息」「AI生成回复」是俄语。复盘前可补中文翻译列：

```powershell
python scripts/translate_logs.py        # 翻译全部未翻译的行
python scripts/translate_logs.py 50      # 只翻最近 50 行
```

相同文本（固定话术）只翻一次（缓存），省 API 调用。需要有效 DeepSeek key。

## 生成可读报告

把日志整理成便于核对的 Markdown 报告（已发送/未发送分组，含客户消息和回复）：

```powershell
python scripts/translate_logs.py 50      # 先补中文（可选）
python scripts/make_report.py 50          # 生成报告，默认最近 50 行
```

报告输出到 `data/发送报告.md`，用记事本或 Markdown 工具打开核对。

## 重要配置

- `account.username_env` / `account.password_env`：ERP 账号密码对应的环境变量名。
- `deepseek.api_key_env`：DeepSeek API key 对应的环境变量名。
- `deepseek.max_retries` / `deepseek.retry_delay_s`：DeepSeek 接口失败时的重试次数和间隔。
- `risk_keywords`：高风险关键词，命中后不自动回复。
- `high_confidence_intents`：允许自动发送的意图类型。
- `loop.max_stores_per_run`：单次最多处理多少店铺。
- `loop.max_convs_per_run`：单次最多处理多少会话。
- `selectors`：网页元素定位配置，后台页面改版时主要改这里。

## 测试

```powershell
python -m pytest -q
```

可选的冒烟脚本：

```powershell
$env:PYTHONPATH="."; python scripts/smoke_login.py
$env:PYTHONPATH="."; python scripts/smoke_read.py
$env:PYTHONPATH="."; python scripts/smoke_loop.py
```

`scripts/smoke_send_one.py` 会真实发送消息，使用前请谨慎确认配置。

> 提示：先用 `auto_send: false` + 小的 `max_sends_per_run` 跑 `python main.py --api` 干跑，确认日志里回复质量没问题，再开 `true` 小批量真发。
