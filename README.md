# 客服消息自动化辅助系统 (MVP)

基于 Playwright 驱动衡哲科技 ERP 客服系统(OZON)，自动读取待回复会话与订单信息，
调用 DeepSeek 生成客户语言(俄/英)的回复并**填入输入框等待人工确认**(不自动发送)。

> 📖 **日常使用请看 [docs/使用手册.md](docs/使用手册.md)**（安装、运行、模式切换、参数、排错）。下面是开发者速览。

## 安装
```
pip install -r requirements.txt
copy .env.example .env   # 然后在 .env 填入有效的 DEEPSEEK_API_KEY
```

## 运行
```
python main.py
```
默认 `python main.py` 执行**多店铺循环**(run_loop)：遍历有未读的店铺(见下方红点说明)，
逐条处理该店 Unread 标签下全部未读会话：读客户消息 + 读订单 → 风控判断 →
(非高风险) 调 DeepSeek 生成客户语言回复填入输入框 → (满足放行条件则)发送 → 写日志。
高风险(退款/投诉/纠纷等)消息不生成回复，仅标记“需要人工处理”。调试单会话用 `run_single`。

发送行为由 `config.yaml` 的 `send.auto_send` 控制：
- `false`(默认)：只填不发(干跑/dry-run)，回复填入输入框等人工确认。
- `true`：仅对**非高风险 + 高置信意图**(thanks/logistics/not_received/urging)自动发送；
  `other`(模糊意图)与高风险永不自动发。发送间有随机延时(`min/max_delay_s`)，
  单次运行发送总量上限 `max_sends_per_run`，发后验证消息确已出现在聊天区。

店铺遍历范围由 `loop.only_red_dot_stores` 控制(默认 `true`)：
- `true`：用 `shoplist` 接口返回的每店 `unread` 字段筛出 `unread>0` 的店铺、并按未读数降序优先处理。
  (界面那个红点是所有店铺统一的装饰圆点、不含未读状态，故改用接口字段；`open_console` 时监听捕获。)
- `false`：遍历全部可见店铺(空 Unread 的店铺自动跳过)。接口未捕获到 unread 时也会自动回退到此兜底。
- 全量覆盖：`open_console` 时路由拦截把 shoplist 请求 `size` 改写为 `loop.shop_page_size`(默认300)，
  左侧渲染全部店铺，循环即可覆盖全部未读店。单轮规模受 `loop.max_stores_per_run`/`max_convs_per_run` 限制。

## 测试
```
python -m pytest -v                      # 纯逻辑单元测试(解析/风控/语言/日志)
$env:PYTHONPATH="."; python scripts/smoke_login.py   # 登录+控制台冒烟(需在仓库根, PowerShell)
$env:PYTHONPATH="."; python scripts/smoke_read.py    # 会话读取冒烟
$env:PYTHONPATH="."; python scripts/smoke_loop.py    # 多店铺循环 dry-run 冒烟(不发送)
$env:PYTHONPATH="."; python scripts/smoke_send_one.py # 单条真实发送验证(谨慎: 会真发1条给客户)
```
> 注：`scripts/` 下的冒烟脚本需要仓库根目录在 PYTHONPATH 上(`$env:PYTHONPATH="."`)；`main.py` 在根目录直接 `python main.py` 即可。

## 说明
- 登录验证码由 ddddocr 自动识别；token 存于 sessionStorage，每次运行自动重新登录。
- 所有页面选择器集中在 `config.yaml` 的 `selectors:` 段，页面改版时只改这里。
- 日志写入 `data/logs.xlsx`，截图存 `screenshots/`(均已 gitignore)。
- 默认 dry-run(只填不发)；开启 `send.auto_send` 后仅对非高风险+高置信意图自动发送，含延时/上限/发后验证。
