# 客服消息自动化辅助系统 — 设计文档（MVP）

日期：2026-06-01
目标系统：衡哲科技多平台 ERP 客服系统（OZON 模块）
登录页：`http://180.167.156.35:7071/#/`
聊天控制台：`http://180.167.156.35:7071/#/reply_ozon`

## 1. 背景与目标

公司内部聚合客服工具聚合了多个 Ozon 店铺的站内信。人工需逐店铺、逐会话查看客户消息并回复，量大且重复。

本系统目标：用 Playwright 驱动浏览器，自动登录、定位待回复会话、读取客户消息与订单信息，调用 DeepSeek 生成回复**填入输入框等待人工确认**（不自动发送），并记录日志、对高风险内容标记人工处理。

**MVP 范围（已确认）**：先做**单店铺（Ozon-817）+ Unread 标签 + 第一条未读会话**的完整闭环：读消息 → 读订单 → AI 生成 → 填入输入框 → 写日志。稳定后再扩展为多店铺循环。

## 2. 关键事实（已实测，非假设）

- **登录有图形验证码**（4 位扭曲字符）。`ddddocr` 本地识别实测可用（一次命中）。方案：会话复用为主、ddddocr 自动重登为辅、再失败转人工。
- **登录 token 存于 `sessionStorage`**（不跨进程持久），`localStorage` 仅有 `login`。→ 持久化用户目录**不能**保住登录态，**每次启动需自动登录**（ddddocr）。
- 登录后**可直接 `goto #/reply_ozon`**，左侧自动加载该账号下全部店铺，无需经过空的 `#/ozon/message` 管理列表页。
- **平台自带中↔俄翻译**：消息气泡为「原文 + `\n\n` + 译文」。客户消息 = `.chartItem.system`（有头像）；我方消息 = `.chartItem.user-seller`（无头像）。
- **回复语言（已确认）**：AI 直接生成**客户语言**（俄/英），填入输入框；不依赖平台翻译。
- 订单面板 `.orderDatas` 含 Customer/Product 两个 tab，字段可解析：`Status Pesanan`、`ID Pesanan`、`Waktu Pemesanan`、`SHIPMENT DATA`、`Logistics`、商品名/SKU/价格/数量。

## 3. 真实选择器表（核心资产）

| 区域 | 选择器 | 备注 |
|---|---|---|
| 登录-账号 | `input[type=text] >> nth=0` | |
| 登录-密码 | `input[type=password]` | |
| 登录-验证码框 | `input[type=text] >> nth=1` | |
| 登录-验证码图 | 尺寸启发式定位的 `img`（宽60-200/高20-80） | ddddocr 识别 |
| 登录-按钮 | `button:has-text('登')` | |
| 店铺列表项 | `.shopList ul li` | 文本=店铺名；选中 `li.currShop` |
| 店铺搜索框 | `.searchShop input.el-input__inner` | |
| 会话标签 | `.msgHeader .el-col`（span 文本 All/Unread/unreply），激活 `.currChoose` | |
| 会话列表项 | `.buyerLists ul li` | 选中 `li.nowBuyer` |
| 未读红点 | `li sup.el-badge__content.is-dot` | 有=未读 |
| 会话ID | `li p:nth-child(1)` | UUID |
| 会话时间 | `li p:nth-child(3)` | |
| 客户消息气泡 | `.chatData .chartItem.system` | 有头像 |
| 我方消息气泡 | `.chatData .chartItem.user-seller` | 无头像 |
| 消息正文 | `.chatWarp .chatType .txt` | `\n\n` 分隔原文/译文 |
| 消息时间 | `.sysTime` | |
| 输入框 | `textarea.el-textarea__inner` | MVP 只填不发 |
| 发送按钮 | `.submit button`（文本 发送） | MVP 不点 |
| 订单面板 | `.orderDatas` | |
| 订单 tab | `.el-tabs__item`（Customer/Product） | |

> 所有选择器集中放在 `config.yaml` 的 `selectors:` 段，代码不写死。坐标类定位仅验证码图用启发式，单独封装在 `browser.py`。

## 4. 项目结构

```
D:\zidonghuifu\
├── main.py              # 入口：编排单会话闭环（MVP）
├── config.yaml          # URL/账密/选择器/筛选/风控词/DeepSeek 配置
├── core/
│   ├── browser.py       # 启动浏览器、登录(含ddddocr验证码)、导航、截图
│   ├── message_reader.py# 读店铺/会话/客户消息/订单信息
│   ├── order_reader.py  # 解析 .orderDatas 文本为结构化字段
│   ├── ai_reply.py      # 语言识别 + DeepSeek 生成回复 + 规则路由
│   ├── risk.py          # 高风险关键词检测（退款/投诉/差评/纠纷等）
│   └── logger.py        # 写 data/logs.xlsx + 结构化运行日志
├── data/
│   └── logs.xlsx        # 处理记录
├── screenshots/         # 异常/关键步骤截图
└── requirements.txt
```

## 5. 单会话处理流程（MVP）

```
启动浏览器(持久化目录) 
  → 打开登录页；若需登录: 填账密 + ddddocr识别验证码 + 提交
  → goto #/reply_ozon，等待店铺列表加载
  → 选中目标店铺(Ozon-817)
  → 点击 Unread 标签
  → 取第一条会话(优先带未读红点)，点击进入
  → 读取客户最后一条消息(.chartItem.system 最后一条，取原文)
  → 读取右侧订单信息(Customer tab → 解析字段)
  → 风控检测(risk.py)：
        命中高风险 → 不生成最终回复，标记“需要人工处理”
        未命中     → ai_reply 识别语言 + 按规则/DeepSeek 生成回复
  → 将回复填入 textarea（不发送）
  → logger 写一行：店铺/会话ID/客户消息/订单号/AI回复/时间/是否已发送(否)/状态
异常(加载失败/元素缺失/超时) → 截图 + 错误日志 + 跳过
```

## 6. AI 回复规则（ai_reply.py）

先做**意图分类 + 语言识别**，再决定走规则模板还是 DeepSeek 自由生成：

- 物流询问 → 结合订单物流状态礼貌回复
- 仅道谢 → 简短礼貌
- 催促包裹 → 安抚 + 当前物流状态
- 未收到货 → 提醒查物流 + 承诺协助跟进
- 退款/投诉/差评/纠纷/赔偿/补发/取消订单 → **不生成最终回复，标记人工处理**（risk.py 前置拦截）
- 语言：从客户原文(去掉中文译文部分)识别，俄语→俄语，英语→英语
- 风格：要求 DeepSeek 输出自然口语，禁止模板腔

DeepSeek 调用：`POST https://api.deepseek.com/chat/completions`，模型 `deepseek-chat`，key 走 `config.yaml`/环境变量。Prompt 注入：客户消息、订单结构化信息、目标语言、风格约束。

## 7. 风控（risk.py）

关键词表（中/俄/英，放 config.yaml）：退款/возврат/refund、投诉/жалоба/complaint、差评/плохой отзыв、纠纷/спор/dispute、赔偿/компенсация、补发/取消订单/отмена 等。命中任一 → 返回 `risk=True`，主流程跳过生成、日志状态=“需要人工处理”、输入框不填。

## 8. 日志（logger.py）

`data/logs.xlsx` 每行字段：处理时间、店铺名、会话ID、客户消息、订单号、订单状态、物流状态、AI生成回复、风险标记、状态(已填充/需人工/异常)、是否已发送(MVP恒为否)。
运行日志同时写文本便于排查。

## 9. 异常处理

- 统一超时与重试封装在 `browser.py`（如 `safe_click`/`safe_text`）。
- 任意步骤异常：`screenshots/{时间戳}_{环节}.png` 截图 + 错误日志 + 当前会话标记异常并继续。
- 登录失效检测：出现密码框即触发 ddddocr 重登；连续失败 N 次转人工提示并停止。

## 10. 非目标（YAGNI / 后续）

- 自动发送（第一版明确不做）
- 多店铺/多会话并发循环（MVP 稳定后再加）
- 图片/附件消息处理
- 快捷短语、系统回复等其它子菜单

## 11. 验收标准（MVP）

对 Ozon-817 的第一条未读会话：能稳定登录 → 进入会话 → 正确读出客户俄语原文与订单号/状态 → 对该退款纠纷案例正确标记“需要人工处理”（不填回复）；对一条普通物流/道谢类消息能生成自然的俄语/英语回复并填入输入框；全过程写入 `logs.xlsx`，异常有截图。
