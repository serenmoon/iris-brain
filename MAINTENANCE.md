# 维护手册

> 面向**接手维护的人**和**接手维护的 AI**。
> 目标：让你在 10 分钟内知道「改哪里、不能改什么、怎么验证、怎么发版」。

本文件是操作性文档；**设计理由**在 [BRAIN.md](./BRAIN.md)，**与上游的关系**在 [FORK.md](./FORK.md)，
**版本历史**在 [CHANGELOG.md](./CHANGELOG.md)。三者不重复，交叉引用。

---

## 0. 怎么用这份文档

按你的目的跳转：

| 你要做的事 | 先读 |
| --- | --- |
| 第一次接触本仓库 | §1 速览 → §3 代码地图 |
| 准备改代码 | **§2 硬规则**（必读，违反会丢数据）→ §6 新增能力清单 |
| 线上出问题了 | §7 排查手册 |
| 要发版 | §9 发布流程 |
| 命令跑不通 | §10 环境陷阱 |

给 AI 的额外建议：**先跑 `python scripts/run_guard.py`**。它 1 秒内告诉你
仓库的自有关键实现是否完整（47 项断言，无需 pytest）。如果这里就失败，
先修它，别看别的。

---

## 1. 30 秒速览

| 事实 | 值 |
| --- | --- |
| 插件标识符 | `astrbot_plugin_iris_memory` —— **永不变**（决定数据目录） |
| 展示名 | 大脑 |
| 仓库 | `github.com/serenmoon/iris-brain`（已与上游脱离） |
| 当前版本 | 见 `metadata.yaml`（当前 `4.00.0`） |
| 宿主 | AstrBot 4.30+ |
| 语言/许可 | Python 3.12（见 `.python-version`）/ AGPL-3.0 |
| 代码规模 | `iris_memory/` 约 62k 行、22 个子模块；另有 Vue 3 管理面板 |
| 定位 | 「大脑」：记忆 + 人格 + 推断 + 知识 + 情绪 + 可观测性 |
| 血统 | 源自 `leafliber/astrbot_plugin_iris_memory`，作者 Leafiber，署名永久保留 |

一句话：**宿主 AstrBot 提供身体（IM 接入、账号、发送），本仓库提供认知。**

---

## 2. 六条硬规则

违反前三条会**丢用户数据**；违反第 4、5 条会让功能**静默失效**（不报错，只是不工作）；
第 6 条是**合并重复能力时的权重约定**，违反会让合并结果失真。

### 规则 1：不改插件标识符 `name`

`metadata.yaml` 的 `name` 决定数据目录 `data/plugin_data/<name>/`。
把它从 `astrbot_plugin_iris_memory` 改成别的，宿主会去读一个空目录，
**用户所有记忆、画像、知识图谱、情绪数据瞬间「消失」**（实际还在旧目录里，
但插件读不到）。

`display_name` 可以随便改，`name` 不行。守卫测试
`test_brand_is_brain_but_identifier_is_frozen` 钉死这一点。

### 规则 2：不改已落盘的键格式

以下字符串**已经被写进数据库**，改格式 = 数据迁移，不是重构：

| 数据 | 格式 | 位置 |
| --- | --- | --- |
| 会话键 | 群号 / `private:<user_id>` | L2 `metadata.group_id`、L1 发件箱 `group_id` 列、图像记忆 `session_id` |
| 人格语料会话键 | `private:<umo>` | `persona_evolution` 语料表 `group_id` |
| 用户标识 | 平台原始 ID（经 `identity.user_id_aliases` 归一） | 画像、L2、L3、学习 |

**私聊记忆的归属**：私聊写入时 `metadata.group_id` 为 `""`（空群桶），
用户归属记录在 `metadata.user_id`（工具写入）或 `metadata.active_users`
（CSV，L1 总结写入）。检索时**靠这两个字段做私聊隔离**，不依赖 `group_id`。
判定逻辑的唯一权威是 `l2_memory/adapter.py` 的 `_metadata_owned_by()`，
与 `delete_by_user` 保持一致；新增涉及用户归属的代码必须复用它，
不要另写一套匹配规则。

会话键的唯一权威是 [`iris_memory/session.py`](./iris_memory/session.py) 的 `SessionRef.key`。
新增代码要平台隔离时用 `platform_key()`，**不要改默认 `key`**。

### 规则 3：不改数据库 schema 而不加迁移

每个存储模块自己管版本号（`PRAGMA user_version`）与升级路径，
参考 `persona_evolution/storage.py` 的 `_migrate` 写法与备份策略
（`<db>.backup_v<N>.db`）。直接改 `CREATE TABLE` 会让老用户启动即崩。

### 规则 4：新增自有能力必须加守卫

`tests/fork/test_fork_features.py` 是本仓库的「防上游覆盖」网。
任何自有功能（新模块、新注入段、新钩子接线）都要在那里加断言，
否则一次上游同步就可能把它删掉，而且**不会报错**。

### 规则 5：版本号只增不减，且必须加引号
```yaml
version: "4.00.0"   # 引号不能省：YAML 会把 1.00 解析成浮点数，宿主校验报错
```

规则（由守卫测试 `test_metadata_version_uses_fork_scheme` 强制）：
三段式 **`X.YY.Z`** —— `X` 大版本（重构/不兼容）、`YY` 功能更新（两位，`00`–`99`）、
`Z` 缺陷修复。所以功能更新是 `4.00.0 → 4.01.0`，**不是** `4.1.0`。
正则：`\d+\.\d{1,2}(\.\d+)?`。版本号**不得以 `3.` 开头**（避开上游 3.x）。

> 历史坑：本仓库曾用 `1.20`，随后向下重编号到 `1.0.0`，导致 `1.5.2 < 1.20`，
> 老用户看不到更新提示。`4.00.0` 一次性越过所有历史编号解决该问题。
> 详见 FORK.md §5。

### 规则 6：合并重复能力时，系统值权重 5～7、用户手工值权重 3～5

同一语义被两套系统各存一份时（例：好感度曾在 `profile.favorability` 与
`emotion.affection` 各存一份），合并按下述权重加权，**以系统累积值为主**：

```
merged = 系统值 × 0.5~0.7 + 用户手工值 × 0.3~0.5
```

| 来源 | 权重 | 理由 |
| --- | --- | --- |
| **系统累积值**（LLM 分析 / 多轮互动演化出来的） | **0.5–0.7** | 有真实行为证据支撑，是多轮互动的客观沉淀 |
| **用户手工值**（管理员在面板里手改的） | **0.3–0.5** | 反映意图与修正，但可能是临时设定或一次性覆盖 |

权重在区间内如何取：**证据越充分越靠 7**（互动轮次多、样本大），
**证据越弱越靠 5**（新用户、轮次少）。

> 实例（`5.00.0` 好感度合并）：情绪中枢 `affection=53.342`（154 轮互动累积，
> 权重 0.7）+ 画像 `favorability=86.0`（管理员手工设定，权重 0.3）
> = **63.14**。

**为什么不能反过来**：用户手工值往往是为了修正系统的明显偏差而设的
（比如从 1 改到 86），它本身不带行为证据；若以它为主，等于让一次性
手工输入覆盖长期积累，下次再有人手改就会再次跳变。

---

## 3. 代码地图

### 3.1 目录职责

```
main.py                    插件入口：宿主钩子注册、组件装配、指令、主动回复
metadata.yaml              插件元数据（name 冻结 / display_name / version / views）
_conf_schema.json          用户可见配置（面板自动渲染）
logo.png                   插件图标（宿主按插件根目录的 logo.png 加载）

iris_memory/
├── session.py             ★ 会话身份 SessionRef（零依赖，格式唯一权威）
├── identity.py            用户 ID 别名映射
├── core/           5720行 钩子实现、组件体系、生命周期、运行日志、persona 解析
├── persona_evolution/ 5201行 人格自迭代：语料采集 → 分析 → 生成 → 审查 → 发布
├── web/            4602行 Dashboard 后端路由（+ frontend/ 是 Vue 源码）
├── l2_memory/      4582行 长期记忆（FAISS + SQLite）
├── learning/       4449行 表达风格 / 对话样例 / 暗语学习
├── l3_kg/          3867行 知识图谱（SQLite 图结构）
├── proactive/      3504行 主动回复：信号门控 → 决策 → 冷却
├── profile/        3337行 用户与群画像
├── dream/          3184行 离线加工：合并 / 矛盾 / 知识归纳 / 剪枝
├── llm/            3030行 推断层：InferenceBackend 协议 + 回退 + Governor 限流
├── platform/       2931行 平台适配器（QQ / Telegram / 通用 / cron）
├── l1_buffer/      2912行 近期上下文缓冲 + 摘要发件箱
├── image/          2665行 图片解析、缓存、配额、图像记忆
├── commands/       2237行 管理指令
├── config/         2147行 配置系统（用户配置 + 隐藏配置）
├── emotion/        1909行 情绪中枢：双驱模型、衰减、潜意识分析
├── tools/          1690行 暴露给 LLM 的工具函数
├── legacy_migration/1690行 旧版数据迁移（v2 → v3）
├── utils/           883行 分词、脱敏、遗忘曲线
├── kb/              647行 知识层：KnowledgeSource 协议 + 宿主 KB 适配 + 探针
├── tasks/           621行 定时任务调度器
└── extras/          617行 错误友好化、Markdown 清理

pages/iris/                前端构建产物（**不要手改**，由 npm run build 生成）
tests/fork/                ★ 守卫测试（自有功能是否还在）
tests/                     其余测试按模块组织，见 tests/README.md
scripts/run_guard.py       ★ 免 pytest 的守卫运行器
scripts/sync_upstream.py   上游同步辅助脚本
```

### 3.2 入口：宿主钩子

全部注册在 `main.py`，**改行为先从这里找对应钩子**：

| 钩子 | 方法 | 职责 |
| --- | --- | --- |
| `event_message_type(ALL)` | `on_message` | 主动回复的消息唤醒：门控 → 标记 → 交给 `on_llm_request` 决策 |
| `event_message_type(ALL)` | `on_all_message` | 记忆侧：全类型消息入 L1 缓冲、图片入队 |
| `on_waiting_llm_request(priority=10)` | `on_waiting_llm_request` | 等模型期间的窗口：后台更新情绪（不增加用户等待） |
| `on_llm_request` | `on_llm_request` | **主链路**：主动回复决策 → 记忆清理 → 上下文注入 → 取得 Governor lease |
| `on_llm_response` | `on_llm_response` | 结算 Token、写调用日志、缓存响应 |
| `after_message_sent` | `on_message_sent` | 机器人消息入主动回复滑动窗口 |
| `on_agent_done` | `on_agent_done` | 对话清理（可选 legacy 策略） |
| `on_decorating_result` | `on_decorating_result` | 发送前：错误友好化 + Markdown 去除 |
| `command("iris_mem")` / `command_group("iris_reply")` | — | 管理指令 |

### 3.3 一次消息的完整链路

```
宿主收到消息
  │
  ├─ on_all_message ──→ core/message_hook.handle_user_message
  │                       ├─ 图片入队 image/
  │                       └─ 入 L1 缓冲（按 SessionRef.key 分队列）
  │
  ├─ on_message ──────→ proactive 信号门控（零 LLM 成本判断值不值得反应）
  │
  └─ 宿主决定调模型
        │
        ├─ on_waiting_llm_request ──→ emotion.record_turn（后台，不阻塞）
        │
        └─ on_llm_request ──→ core/llm_request_hook.preprocess_llm_request
              │
              │  并行收集（asyncio.gather，每个 stage 有超时与降级）：
              │    image_context / l1 / profile / emotion / l2 / l3 / kb / learning
              │
              ├─ _apply_request_budget（Token 预算裁剪，按比例归一）
              ├─ _inject_to_extra_user_content_parts（拼成多个 <iris:*> 段）
              └─ 写入 extra_user_content_parts（**不碰 system_prompt**，保护提示词缓存）

注入顺序（= 优先级递减）：
  情绪 → L1 → 画像 → L2 → L3 → 外部知识 → learning
```

**关键设计**：所有动态内容都走 `extra_user_content_parts` 并 `mark_as_temp()`，
不改 `system_prompt`，否则每轮都会击穿宿主的提示词缓存。

### 3.4 组件体系

组件在 `core/lifecycle.py:create_components()` 里**按顺序**创建，
每个组件实现 `Component`（`name` / `initialize` / `shutdown`）。
拿组件用 `component_manager.get_available_component("<name>")`。

注册顺序（有依赖含义，改动要谨慎）：

```
LLMManager → PersonaResolver → L1Buffer → Learning → PersonaEvolution
  → L2Memory → L3KG → TaskScheduler → ProfileStorage
  → Emotion → Knowledge → Image(Quota/Cache/Coordinator)
```

初始化模式：`EAGER`（阻塞完成）与 `BACKGROUND`（后台，`wait_for_background_init`）。
`initiate_backfill` 之类的延迟工作依赖后台组件就绪。

---

## 4. 数据地图

### 4.1 磁盘布局（`data/plugin_data/astrbot_plugin_iris_memory/`）

路径来自 `StarTools.get_data_dir()`，即 `data/plugin_data/<name>/`。

| 路径 | 内容 |
| --- | --- |
| `faiss/memory_<persona_id>/metadata.db` | L2 长期记忆元数据（每 persona 一套） |
| `faiss/memory_<persona_id>/` 其余文件 | FAISS 索引 |
| `l3_graph/graph.db` | L3 知识图谱 |
| `l1_summary_outbox.db` | L1 → L2 摘要发件箱（**可重放**，防丢） |
| `learning/learning.db` | 表达模式 / 对话样例 / 暗语 / 候选 |
| `persona_evolution/persona_evolution.db` | 语料、任务、Run、Revision |
| `emotion/emotion.db` | 自身与逐用户的双驱状态、好感 |
| `dream/cursor.db` | 梦境任务游标（增量加工位置） |
| `image_cache/` | 图片解析缓存（含 `telegram/` 临时下载） |
| `hidden_config.json` | 隐藏配置（面板「隐藏参数」页读写） |
| `ui_preferences.json` | 面板 UI 偏好 |
| `legacy_backup/` | 旧版迁移前的备份 |

### 4.2 宿主 KV（不在上面目录里）

走 `KVStorage` 协议（宿主 KV），**不会随插件目录备份**：

- 画像（用户 / 群）
- 主动回复状态与统计
- Token 统计
- 图片配额（`image_parsing_quota`）

> 备份时两者都要：`data/plugin_data/<name>/` + 宿主的 KV。
> 正确做法是用面板「数据管理」页导出，它会同时覆盖。

### 4.3 冻结点

见 §2 规则 2。另外：

- **`pages/iris/` 是构建产物**，手改会在下次构建被覆盖；
- **`PRIVATE_SESSION_PREFIX = "private:"`** 的语义（群号 vs 私聊键）不能变。

---

## 5. 配置地图

两套配置，**不要混**：

| | 用户配置 | 隐藏配置 |
| --- | --- | --- |
| 定义 | `_conf_schema.json` | `iris_memory/config/defaults.py:HiddenConfig` |
| 面板 | 卡片式表单自动渲染 | 「隐藏参数」页 |
| 读取 | `get_config().get("段.键", 默认)` | `get_config().get("键", 默认)` |
| 用途 | 用户可调的功能开关 | 内部调优参数（预算、阈值、批大小） |

用户配置的 13 个段：`l1_buffer` `l2_memory` `l3_kg` `profile` `learning`
`persona_evolution` `emotion` `kb` `proactive` `context_control`
`scheduled_tasks` `isolation_config` `identity` `extras`。

加配置项的正确做法：

1. 用户可调 → 改 `_conf_schema.json`（注意保持 2 空格缩进，别整文件重排）；
2. 内部参数 → 在 `HiddenConfig` 加 dataclass 字段，**带 `metadata={"description","group"}`**
   （前端据此自动分组渲染，无需改路由）；
3. 代码里用 `config.get(...)` 并**永远给默认值**（老用户配置里没有新键）。

---

## 6. 如何新增一个能力（清单）

按顺序做，别跳步。

### 第 1 步：先定脑区

回答「它属于哪个脑叶或深部结构」。答不出来说明边界没想清，**先别写**。
判据在 [BRAIN.md §脑区映射](./BRAIN.md)。

### 第 2 步：定目录

- 新能力 → `iris_memory/<新模块>/`（不要塞进 `core/`，那是钩子与基础设施）；
- 只是给已有能力加参数 → 改对应模块；
- 要暴露给宿主/面板 → 加 `web/routes/*.py`。

### 第 3 步：实现

按需从这三类里选：

| 需要 | 写法 |
| --- | --- |
| 有生命周期（连接、定时任务） | `Component` 子类，在 `create_components()` 注册 |
| 跨模块调用 | 在模块 `__init__.py` 导出协议/工厂 |
| 触碰宿主 | **只允许**在 `platform/`、`core/`、`backends/`、`web/routes/` 里 |

### 第 4 步：接线

| 位置 | 改什么 |
| --- | --- |
| `core/lifecycle.py` | 组件注册（带 `config.get("<段>.enable")` 守卫） |
| `core/llm_request_hook.py` | 若要注入：加 `_collect_xxx` + `asyncio.gather` + 注入段 |
| `main.py` | 若需要新钩子 |
| `_conf_schema.json` / `defaults.py` | 配置项 |

### 第 5 步：加守卫

在 `tests/fork/test_fork_features.py` 加断言。最少两条：

1. **模块存在**（文件 + 关键类/函数名）；
2. **接线存在**（在 lifecycle / hook / 路由里被引用）。

如果是**关键链路**（注入、会话键、推断后端），再加一条行为断言——
优先做成「加载真实模块跑一遍」，而不是纯字符串匹配。
例子见 `test_session_key_matches_legacy_get_session_id`。

### 第 6 步：验证

```bash
python scripts/run_guard.py          # 必跑，秒级
```

若装了 pytest 再跑全量：

```bash
python -m pytest tests/ -q
```

### 第 7 步：记录

- `CHANGELOG.md` 加条目（`[Unreleased]` 或新版本段）；
- 改版本号（见规则 5）；
- 若影响架构判断 → 同步 `BRAIN.md`；若影响用户用法 → 同步 `README.md`。

---

## 7. 排查手册

| 症状 | 先看哪里 |
| --- | --- |
| 记忆没注入 / 机器人用第三人称复述自己 | 面板「运行日志 → 注入」，看各 section 的字符数与 `injected` 标记；再看「隐藏参数 → Token 预算」是否把小段裁空 |
| L2 检索为空 | 「L2 记忆」页是否为空；`llm_manager` 是否可用（Embedding Provider 缺失时 L2 会等待）；`tests/l2_memory` |
| 主动回复不发言 | 「主动回复」页看冷却与门控；运行日志的 `proactive` 条目有决策动机与 `should_speak` |
| 情绪不动 | 「大脑状态 → 情绪中枢」看 `user_count`；确认 `emotion.enable`；日志搜「潜意识情绪分析失败」（LLM 不可用会走中性增量） |
| 知识库没生效 | 「大脑状态 → 知识层」点「运行探针」，它直接列出缺失/损坏/无结果的库 |
| 模型回复风格突变 | 检查是否同时启用了 `astrbot_plugin_affection`（会双重注入情绪，启动日志有警告） |
| 面板页面空白 | 浏览器控制台；确认 `pages/iris/` 存在且 `iris.js` 可访问（宿主会给资源加短时 token） |
| 插件加载失败 | 搜日志「大脑插件初始化失败」；`_conf_schema.json` JSON 非法或 `metadata.yaml` YAML 非法都会导致 |
| 升级后数据「没了」 | 99% 是 `name` 被改了或换了数据目录；去 `data/plugin_data/` 看有几个目录 |

**通用第一步**：面板「运行日志」页 + 「大脑状态」页。这两个页面就是为了替代翻日志而做的。

---

## 8. 开发命令

### 8.1 守卫测试（无需 pytest，推荐先跑）

```bash
python scripts/run_guard.py            # 全部 47 项
python scripts/run_guard.py session    # 过滤
python scripts/run_guard.py -q         # 只看汇总
```

等价于 `python -m pytest tests/fork -q`，但不需要装 pytest。

### 8.2 全量测试（需要 pytest **和宿主 astrbot 包**）

测试**直接 import 宿主**（如 `from astrbot.api.message_components import At`），
所以只有 pytest + requirements 还不够，必须能 import `astrbot`：

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt -r requirements-dev.txt   # Windows
.venv/bin/python -m pip install -r requirements.txt -r requirements-dev.txt       # Linux/macOS

# 二选一拿到 astrbot：
#   A. 用 AstrBot 源码（推荐，版本确定）：
#      PYTHONPATH=/path/to/AstrBot python -m pytest tests/ -q
#   B. 从 PyPI 装：.venv/Scripts/python -m pip install astrbot

python -m pytest tests/ -q
```

> **实测基线（2026-12，Python 3.12.14 + AstrBot 4.30.3 源码）**：
> `2098 passed, 20 failed, 1 skipped, 1 error`。
> 那 20 个失败**在改动前就存在**（已用 `dist/1.5.2.zip` 解包出的原始树对照确认），
> 不是新引入的回归。改动前请以同样的方式自建基线再比较，不要看总数下结论。

**代理坑**：本机若设了 `HTTP_PROXY=127.0.0.1:7890` 而代理未启动，`pip` 会报
`ProxyError`。加 `--proxy ""` 并清掉这几个环境变量即可。

### 8.3 前端（**只有**改了 `iris_memory/web/frontend/` 才需要）

```bash
cd iris_memory/web/frontend
npm ci                    # 首次
npm run build             # 产物写入 ../../../pages/iris/
```

构建会把 `pages/iris/` 整个清空重建，所以**产物文件的变化要一起提交**。
改了前端却没重新构建 = 用户看到的还是旧界面。

### 8.4 本地校验

```bash
# 语法：编译整包（跨平台，不依赖 shell 通配符展开）
python -c "import compileall,sys; sys.exit(0 if compileall.compile_dir('iris_memory', quiet=2) and compileall.compile_file('main.py', quiet=2) else 1)"

# 配置 schema 必须是合法 JSON（非法会让插件加载失败）
python -c "import json;json.load(open('_conf_schema.json',encoding='utf-8'));print('schema OK')"

# metadata.yaml 必须是合法 YAML，且 version 解析为字符串（加引号）
python -c "import yaml;d=yaml.safe_load(open('metadata.yaml',encoding='utf-8'));print(d['name'],d['display_name'],repr(d['version']))"
```

> 编译会产生 `__pycache__/` 与 `.pyc`，提交前清掉（`.gitignore` 已覆盖大部分，
> 但手动确认一次更稳）。

### 8.5 提交前

```bash
python scripts/run_guard.py     # 必须 47/47
git status                      # 确认没有 node_modules / 临时文件
```

---

## 9. 发布流程

本仓库的版本号与 `metadata.yaml` 绑定，宿主按它判断更新。

### 9.1 改版本

1. `metadata.yaml` 的 `version`（**加引号**）；
2. `README.md` 的「当前版本」行（守卫测试会校验版本号出现在 README 里）；
3. `FORK.md` 的版本节点表 + 升级提示里的版本号；
4. `CHANGELOG.md`：把 `[Unreleased]` 内容归入新版本段，并写日期。

### 9.2 打包

产物必须是**正斜杠路径的 zip**（Windows 的 `Compress-Archive` 会产生反斜杠条目，
Linux 解压会失败）。用本仓库历史上验证过的方式：以 `git ls-files` 为清单，
用 `System.IO.Compression.ZipArchive` 逐条写入。

校验：条目数、反斜杠条目数必须为 0、关键文件存在、`metadata.yaml` 里版本正确。

### 9.3 发布

```bash
git add <显式路径>                  # 不要 git add -A
git commit -m "feat(scope): 中文描述"
git push origin master
git tag -a v4.00.0 -m "..." && git push origin v4.00.0
```

然后建 Release 并上传 zip；发布后**下载回来比 SHA256**，确保上传没损坏。

### 9.4 版本兼容速查

| 用户当前版本 | 能否面板直接更新 |
| --- | --- |
| `1.0.0` ~ `1.5.x` | ✅ 能（版本号更大） |
| `1.20`（旧仓库终态） | ❌ 不能，需卸载重装（`1.x.0 < 1.20`） |

---

## 10. 环境陷阱

这些都是**真实踩过**的，不是理论风险。

### 10.1 Windows / PowerShell

| 陷阱 | 表现 | 处理 |
| --- | --- | --- |
| 控制台显示中文乱码 | `Get-Content` 输出乱码 | **只是显示问题**。用 `read` 工具或 `[System.IO.File]::ReadAllText(path, UTF8)` 确认；**不要**回写重编码 |
| `Get-Content` 行号不准 | 行号对不上实际 | 用 `read`/`grep` 工具取行号，别用 PowerShell 数行 |
| `Compress-Archive` 产生反斜杠条目 | Linux 解压失败 | 用 `ZipArchive` 逐条写，路径用 `/` |

### 10.2 Git / 网络

| 陷阱 | 表现 | 处理 |
| --- | --- | --- |
| `schannel: SEC_E_NO_CREDENTIALS` | `git ls-remote/push` 失败 | `git -c http.sslBackend=openssl ...` |
| 推送无响应 | 卡住 | 系统代理（如 `127.0.0.1:7890`）需显式 `HTTPS_PROXY`；端口会变，先 `Test-NetConnection` |
| `pre-push` 钩子阻止推送 | `fork-guard: ...已阻止推送` | 钩子已改为优先调用 `python scripts/run_guard.py`（无需 pytest），只有该脚本缺失时才回退 pytest。若仍被拦截，说明守卫真的失败：跑 `python scripts/run_guard.py` 看具体哪条断言。确需绕过用 `--no-verify`（**并在 PR/CHANGELOG 说明**） |
| 远端仓库是 SHA-256 | `the receiving end does not support ... hash algorithm` | 仓库创建时必须选 SHA-1，需重建仓库 |

### 10.3 npm

| 陷阱 | 表现 | 处理 |
| --- | --- | --- |
| 默认 cache 在 `C:\Program Files\nodejs\node_cache` | `EPERM` | `npm ci --cache <可写目录>` |
| 没装 `node_modules` 就跑 build | 模块找不到 | 先 `npm ci` |
| 改了前端没 build | 用户看不到改动 | 必须 `npm run build` 并提交 `pages/iris/` |

### 10.4 代码层面

| 陷阱 | 说明 |
| --- | --- |
| `generate()` 不透传 `system_prompt` | 需要 system prompt 时用 `generate_direct()`（它同时绕过钩子，避免递归注入） |
| 改 `system_prompt` 会击穿缓存 | 动态内容一律走 `extra_user_content_parts` + `mark_as_temp()` |
| `_function_body()` 不适用于类方法 | 守卫测试里提取方法体要用 `_method_body()`，否则会把后续方法一起吞进来 |
| 私有会话键有两种格式 | L1 用 `private:<user_id>`，人格语料用 `private:<umo>`。**语义不同，都有落盘数据，别统一** |

---

## 11. 文档索引

| 文档 | 读它的理由 |
| --- | --- |
| [README.md](./README.md) | 用户向：装什么、怎么配、有什么能力 |
| **本文件** | 维护向：改哪里、不能改什么、怎么验证发布 |
| [BRAIN.md](./BRAIN.md) | 设计向：为什么分层、脑区映射、各部分取舍理由 |
| [FORK.md](./FORK.md) | 血缘向：与上游的关系、版本规则、升级提示 |
| [CHANGELOG.md](./CHANGELOG.md) | 历史向：每个版本改了什么、为什么 |
| [tests/README.md](./tests/README.md) | 测试目录与模块的对应关系 |
| `_conf_schema.json` | 用户配置项的**唯一权威**（含 hint 文案） |
| `iris_memory/config/defaults.py` | 隐藏配置的**唯一权威**（含分组与说明） |

---

## 附：给 AI 的最小工作流

1. `python scripts/run_guard.py` —— 确认起点健康（应 47/47）；
2. 读 §2 六条硬规则；
3. 用 `grep`/`read` 定位要改的文件（别整文件读，`core/*.py` 单文件可能 2000+ 行）；
4. 改完后：`python scripts/run_guard.py` + 编译检查 + （若改了前端）`npm run build`；
5. 加守卫断言（§6 第 5 步）；
6. 更新 CHANGELOG 与版本号（§9）；
7. 提交时**显式列路径**，不要 `git add -A`。

**不确定的事不要猜。** 这个仓库的很多「奇怪写法」都是踩坑换来的，
在动它之前先找到对应的注释、CHANGELOG 条目或守卫测试——找不到就先问。
