# 全量店铺覆盖（处理全部未读店铺）设计文档

日期：2026-06-02
基于：`2026-06-02-multistore-autosend-design.md`（多店铺循环+自动发送，已完成）
目标：让循环覆盖账号下**全部未读店铺**（当前 174 店中 89 个 unread>0），而非仅界面默认加载的前 50 店。

## 1. 背景（live 探测结论）

- `shoplist` 接口 `GET /shopeeApi/ozon/conversations/shoplist?page=1&size=50&type=0&user=许丹`：
  - `size=300` 一次返回全部 **174 店**，其中 **89 店 unread>0**（接口按未读降序，故前 50 恰好都未读）。
- 界面左侧 `.shopList ul li` **只渲染 app 请求的那一页（50 条）**；滚动不懒加载、店铺搜索框结果不渲染到主列表（路径不可靠）。
- **路由拦截把 app 自身 shoplist 请求的 `size=50` 改写为 `size=300`，DOM 渲染出全部 174 个 li**（已实测，含原本第 50 名之后的店铺）→ 现有 `select_shop`（按名点 li）即可选中任意店铺。

## 2. 方案（核心）

在 `BrowserSession` 注册 Playwright 路由拦截器，改写主 shoplist 请求的 `size` 参数为 `loop.shop_page_size`（默认 300）。效果：
- 左侧 DOM 渲染全部店铺 → `select_shop` 对任意未读店可点。
- `open_console` 捕获到的 `shop_unread` 映射含全部 174 店 → `list_unread_stores` 现有的 `unread>0` 筛选 + 降序排序，自然得到全部 89 个未读店（无需改其逻辑）。
- **仅改写主列表请求**（URL 不含 `shop_name=` 的那个）；搜索类请求不动。

## 3. 运行上限（已确认：加可配置上限）

config `loop` 新增：
- `shop_page_size: 300` — 改写后的页大小（覆盖全部店铺）。
- `max_stores_per_run: 20` — 单轮最多处理的店铺数（店铺已按未读降序，故取未读最多的前 N 店）。
- `max_convs_per_run: 100` — 单轮最多处理的会话总数（跨店累计）。

`process_all` 强制上限：
- 遍历 `list_unread_stores` 结果时，处理到第 `max_stores_per_run` 个店即停止外层循环。
- 每处理一条会话累加计数，达到 `max_convs_per_run` 即停止整个循环。
- 上限可调大；设默认值防止单轮失控/DeepSeek 费用过高。

## 4. 模块改动

| 文件 | 改动 |
|---|---|
| `core/shop_unread.py` | 新增纯函数 `rewrite_size(url: str, size: int) -> str`（替换 url 中 `size=\d+`；无 size 参数时原样返回）。放此模块因其与 shoplist 接口相关。 |
| `core/browser.py` | `start()` 末尾注册 `self.page.route("**/conversations/shoplist*", handler)`：handler 对不含 `shop_name=` 的请求用 `rewrite_size(url, cfg["loop"]["shop_page_size"])` 改写并 `continue_(url=...)`，其余 `continue_()`。`open_console` 的 shop_unread 捕获逻辑不变（现在拿到全量）。 |
| `core/store_navigator.py` | `process_all` 增加上限：外层按 `max_stores_per_run` 截断 store 列表；内层维护会话计数，达 `max_convs_per_run` 停止。`list_unread_stores` 逻辑不变。 |
| `config.yaml` | `loop` 段新增 `shop_page_size`/`max_stores_per_run`/`max_convs_per_run`。 |

## 5. 测试

**单元（纯逻辑 TDD）：**
- `rewrite_size`：`size=50`→`size=300`；含其它参数时只改 size；无 size 参数时原样返回；不同 size 值。

**冒烟（真实站点）：**
- 路由拦截后 `open_console`：断言 `.shopList ul li` 数 > 50（应 ~174），`session.shop_unread` 含 > 50 条，`list_unread_stores` 返回数 ≈ 89 且按未读降序。
- dry-run 跑循环并验证上限：设 `max_stores_per_run=2`、`max_convs_per_run=5`，断言处理店铺数 ≤ 2、会话数 ≤ 5、`sent==0`。

## 6. 错误处理

- 路由改写失败/异常：handler 兜底 `continue_()`（原请求），退化为仅前 50 店——不影响可用性。
- shop_unread 未捕获：`list_unread_stores` 已有兜底返回全部可见店铺。
- 单店/单会话异常：沿用现有 try/except continue，不中断循环。

## 7. 非目标（YAGNI）

- 不改 app 的分页 UI、不依赖店铺搜索框。
- 不做跨运行的"已处理持久化"（dry-run 下重复运行会重复填充，可接受；发送模式下已发会话离开 Unread 自然不重复）。

## 8. 验收标准

- 开启拦截后，`list_unread_stores` 能返回全部约 89 个未读店（按未读降序），DOM 中这些店均可被 `select_shop` 选中。
- `process_all` 严格遵守 `max_stores_per_run`/`max_convs_per_run` 上限。
- dry-run 冒烟通过且 `sent==0`；既有 36 单测不回归，新增 `rewrite_size` 单测通过。
