# 客服消息自动化辅助系统 (MVP)

基于 Playwright 驱动衡哲科技 ERP 客服系统(OZON)，自动读取待回复会话与订单信息，
调用 DeepSeek 生成客户语言(俄/英)的回复并**填入输入框等待人工确认**(不自动发送)。

## 安装
```
pip install -r requirements.txt
copy .env.example .env   # 然后在 .env 填入有效的 DEEPSEEK_API_KEY
```

## 运行
```
python main.py
```
单店铺(config.yaml 中 target.shop，默认 Ozon-817) + target.tab(默认 Unread) 的第一条会话：
读客户消息 + 读订单 → 风控判断 → (非高风险) 调 DeepSeek 生成回复填入输入框 → 写日志。
高风险(退款/投诉/纠纷等)消息不生成回复，仅标记“需要人工处理”。运行结束后在交互式终端会
暂停等待回车再关闭浏览器(便于人工确认/发送)；非交互运行则直接结束。

## 测试
```
python -m pytest -v                      # 纯逻辑单元测试(解析/风控/语言/日志)
$env:PYTHONPATH="."; python scripts/smoke_login.py   # 登录+控制台冒烟(需在仓库根, PowerShell)
$env:PYTHONPATH="."; python scripts/smoke_read.py    # 会话读取冒烟
```
> 注：`scripts/` 下的冒烟脚本需要仓库根目录在 PYTHONPATH 上(`$env:PYTHONPATH="."`)；`main.py` 在根目录直接 `python main.py` 即可。

## 说明
- 登录验证码由 ddddocr 自动识别；token 存于 sessionStorage，每次运行自动重新登录。
- 所有页面选择器集中在 `config.yaml` 的 `selectors:` 段，页面改版时只改这里。
- 日志写入 `data/logs.xlsx`，截图存 `screenshots/`(均已 gitignore)。
- 第一版不自动发送，回复仅填入输入框等待人工确认；多店铺循环为后续扩展。
