# Changelog

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

（暂无）

## [5.00.1] - 2026-12-12

**把「合并重复能力时的权重约定」写进维护手册，成为硬规则 6。**

### Added

- `MAINTENANCE.md` §2 新增**规则 6**：同一语义被两套系统各存一份时，
  合并权重按「系统累积值 5~7 / 用户手工值 3~5」加权，**以系统值为主**。

  这条来自本次好感度合并的实际决策：情绪中枢 `affection=53.342`
  （154 轮互动累积，权重 0.7）+ 画像 `favorability=86.0`（管理员手工设定，
  权重 0.3）= 63.14。

  手册里同时写清了「为什么不能反过来」：用户手工值往往是为了修正系统
  偏差而设（比如从 1 改到 86），本身不带行为证据；以它为主等于让一次性
  手工输入覆盖长期积累，下次再手改就会再次跳变。

- 守卫 `test_merge_weight_policy_is_documented` 钉住这条规则的存在与权重
  区间，防止后续整理文档时被删掉、下次合并又从头讨论一遍。

### Verified

- 守卫 55 → **56 项**全部通过；变异测试确认有效：删掉规则 6 → 守卫 FAIL。
- 全量 `pytest tests/`：**2132 passed, 17 failed**，与已知失败集合一致，
  **无新增回归**。

### 兼容性

- 纯文档与守卫变更，无运行时代码改动，无数据变更。
- 版本号 `5.00.0 → 5.00.1`（修订位）。

## [5.00.0] - 2026-12-12

**好感度收归情绪中枢统一管理，画像不再演化 —— 不兼容变更。**

### 为什么要合并

好感度此前在两个地方各存一份，语义完全相同却各自演化：

| | 画像 `favorability` | 情绪中枢 `affection` |
| --- | --- | --- |
| 更新源 | 画像分析 LLM | 潜意识 LLM（每条消息） |
| 单轮上限 | ±20 | ±5 |
| 存储 | `user_profile:*`（KV） | `emotion.db · emotion_user` |
| 注入 | `好感度: 65(熟悉)` | `好感度：52.3/100` |

后果有三条：模型同时收到**两个不同的好感度数字**不知道信哪个；
同一件事被两套 LLM 各算一次（成本翻倍）；排查问题要同时看两个库。

根因是情绪中枢整体移植自 `middcom/astrbot_plugin_affection`，
而画像系统早就有了自己的好感度，移植时没有做归属划分。

### Changed（不兼容）

- **好感度归情绪中枢**（`emotion.affection`）统一维护；画像侧不再用
  `favorability_delta` 演化，只保留字段值用于展示与手工设定。
- **注入去重**：归情绪中枢后，画像 section 不再重复输出好感度，
  模型只看到一个数字。
- **画像分析不再产出 `favorability_delta`**：省一个 LLM 输出字段。

### Added

- 配置 `profile.favorability_owned_by_emotion`（默认 `true`）。
  设为 `false` 可完整回退到「画像自己维护好感度」的旧行为。
- `EmotionComponent._seed_affection_from_profile()`：老用户首次交互时，
  把画像里的历史 `favorability` 一次性迁入 `emotion.affection`，
  避免被重置成 `initial_affection`。

### Migration

已有数据按 **情绪 0.7 / 画像 0.3** 加权合并（画像值多为手工设定，
情绪值是 154 轮真实互动累积，故以情绪为主）：

```
new_favorability = affection × 0.7 + favorability × 0.3
```

本次实测：`53.342 × 0.7 + 86.0 × 0.3 = 63.14`

- **无需 schema 变更**：`emotion_user.affection` 列保留，继续作为唯一写入点。
- 老用户画像值会在首次交互时自动迁入，无需手工跑脚本。

### Verified

- 守卫测试 52 → **55 项**全部通过，新增 3 条钉住归属关系。
  变异测试确认有效：把归属开关默认改成 `false`（模拟双写回归）→ 守卫 **失败 3 项**。
- `tests/profile`：**113 项全部通过**。
  其中 6 项原断言「画像会更新 favorability」，已按新架构更新为
  显式关闭归属开关后再测旧行为。
- 全量 `pytest tests/`：**2126 passed, 19 failed**。与已知失败集合逐条一致，
  **无新增回归**。
- 数据合并实测：`emotion 53.342 × 0.7 + profile 86.0 × 0.3 = 63.14`，
  写回并回读确认。

### 回退方法

1. `profile.favorability_owned_by_emotion` 设为 `false` → 恢复双写旧行为
2. 数据回滚：把 `favorability` 改回合并前的 86（或按需调整）

版本号 `4.02.0 → 5.00.0`（大版本：不兼容的行为变更）。

## [4.02.0] - 2026-12-12

**「检索哪些知识库」改为面板勾选，不再需要手填名称。**

### Changed

- `kb.sources` 增加 `_special: "select_knowledgebase"` 标记，面板改用 AstrBot
  原生知识库选择器（带搜索、多选、显示文档数与块数），与框架自身的知识库
  配置体验一致。

  此前是纯文本框，需要**手动输入知识库名称**——名字打错、改名、或不确定
  存在哪些库时都会静默失效（表现为「知识层启用了但检索不到内容」）。

### 兼容性

- 配置格式不变：控件输出的仍是 `kb_name` 字符串数组，与 `kb.sources`
  原有类型（`list[string]`）完全一致，**已有配置无需迁移**。
- 消费端（`kb/component.py:_read_source_names`）本就同时接受列表与逗号
  分隔字符串，本次只改渲染方式，不改数据语义。
- 无后端代码变更，`_special` 完全由宿主前端消费。

### Verified

- `_conf_schema.json` JSON 合法，`kb.sources` 解析结果含 `_special` 标记。
- 守卫测试 **52 项**全部通过。
- `tests/config` + `tests/fork`：67 passed，1 failed
  （`test_schema_defaults_match_dataclass_defaults` 为**既存失败**，
  已用 1.5.2 原始树对照确认，未覆盖键集合与改动前完全相同）。
- 版本号 `4.01.1 → 4.02.0`（功能更新，`YY` +1）。

## [4.01.1] - 2026-12-12

**别名方向自检 + 配置文件 BOM 兼容。**

起因是一次真实事故：`identity.user_id_aliases` 方向写反
（`{"8495766039": "柠 夏"}` 而非 `{"柠 夏": "8495766039"}`），
导致 Telegram 真实 ID 被归一成网页面板登录名，检索走进空桶，
历史画像与记忆全部「看不见」。

两个方向在语法上都合法，类型检查抓不到；旧代码只在 JSON 解析失败时告警，
方向反了却静默工作——这是本次优化的核心动机。

### Added

- **别名方向自检**（`identity._warn_suspicious_direction`）：
  解析别名时检查每个条目，若「源」像平台 ID（纯 ASCII、无空格）而「目标」
  不像（含中文/空格等），判定方向可疑并输出告警，同时提示正确写法。

  **只告警、不自动纠正**——纠正会改变管理员意图，属于数据迁移范畴，
  不应在消息链路里静默发生。

### Fixed

- **配置文件 BOM 导致「配置在却不生效」**：
  `hidden_config.py` 与 `l2_memory/adapter.py` 读 JSON 用 `encoding="utf-8"`，
  遇到 Windows 记事本/面板编辑器写入的 BOM 会抛
  `Unexpected UTF-8 BOM`，前者表现为隐藏配置静默回落默认值，
  后者表现为 `index_meta.json` 元数据被丢弃。统一改为 `utf-8-sig`。

### Verified

- 新增 6 项方向自检测试（`tests/platform/test_identity.py`），
  连同原有用例共 **20 项全部通过**：
  - 写反时告警且不改变解析结果
  - 正确方向不误报
  - ID→ID、昵称→昵称均不误报（无法判断方向时不打扰）
  - dict 形式配置同样自检
  - 改好配置后立即生效（缓存键是原始文本，不会被错误状态粘住）
- **BOM 兼容实测**：带 BOM 的 `hidden.json` 修复后能正确加载
  （`l2_timeout_ms=9999` 读出），无 BOM 文件回归正常（`7777`）。
- 守卫测试 **52 项**全部通过。
- 全量 `pytest tests/`：**2127 passed, 18 failed**。
  与已知失败集合逐条一致，**无新增回归**。

### Compatibility

- 无行为变更：正常配置下解析结果与旧版完全相同，仅在可疑方向时多一条告警。
- 无存储格式变更，不需数据迁移。
- 版本号 `4.01.0 → 4.01.1`（修订位，缺陷修复）。

## [4.01.0] - 2026-12-12

**「自动暗语漏斗」的候选簇支持删除。**

此前「学习管理 → 自动暗语漏斗」只能看不能清：误判的候选、明显的普通词
（如「老婆」「能查看该消息」）会一直占着列表，无法清理。本次加上删除入口。

### Added

- **暗语候选删除**：漏斗表格新增操作列，可逐个删除候选簇，
  带二次确认并提示将连带删除的同源片段数量。
- 后端新增 `POST /learning/candidates/delete` 与
  `LearningStorage.delete_jargon_candidates()`。

### 关键设计：按簇展开删除，而不是删代表行

候选簇是**运行时聚合出来的视图**——一个簇对应 `jargon_candidate` 里多条
同源片段（表里「已折叠 N 个片段」就是这个含义）。如果只删代表行，
其余片段会在下一轮聚合里重新组合成簇，表现为**「删了又回来」**。

因此前端传的是簇的 `candidate_ids`（已展开的成员 ID），存储层按这些 ID
批量删除，并一并清理 `jargon_candidate_daily` 证据行，避免孤儿数据。

### Verified

- 新增 4 项存储层回归测试（`tests/learning/test_storage.py`），
  连同原有用例共 **29 项全部通过**：
  - 删除簇连带删掉全部 3 个同源片段，且证据行为 0
  - 单片段簇删除有效
  - 空 ID 列表不报错、不误删
  - 删除一个簇不影响其它簇
- **行为级对照**（直接跑真实存储层）：

  ```
  删除前: 簇数=1, 成员数=3
  删除:   展开 3 个成员 -> 实际删除 3 行
  删除后: 簇数=0   ✅ 未复活

  反例（只删代表行）: 簇数=1  ← 印证会从剩余片段重新成簇
  ```

- 前端 `vue-tsc --noEmit` 类型检查通过；`vite build` 成功，
  `pages/iris/` 产物已重新生成。
- 守卫测试 50 → **52 项**全部通过，并做变异测试确认：
  把前端改回 `item.id`（只删代表行）→ 守卫 `FAIL`（exit 1）。
- 全量 `pytest tests/`：**2118 passed, 18 failed**。与已知失败集合一致，
  **无新增回归**（`test_budget_enforces_minimum_start_interval` 为既知时序抖动）。

### Compatibility

- 无存储 schema 变更，不需数据迁移。
- 只增删除能力，原有审查/启用/禁用流程不变。
- 版本号 `4.00.1 → 4.01.0`（功能更新，`YY` +1）。

## [4.00.1] - 2026-12-11

**修复私聊跨用户记忆泄漏（P0）。**

### Fixed

- **私聊记忆跨用户泄漏**：私聊的记忆统一写入空群桶（`platform` 层把
  `private:<user_id>` 还原为 `""`），而 `retrieve()` 只按 `persona_id` 与
  `group_id` 过滤。私聊时 `group_id` 为空 → **完全不过滤**，于是用户 A 的
  私聊记忆会被注入到用户 B 的 prompt，再由模型复述出去。这是经模型中转的
  保密性泄漏，且原先没有任何配置可以关闭。

  修复方式：

  - `retrieve()` / `retrieve_hybrid()` / `_search_with_vector()` /
    `_search_with_keyword()` / `retrieve_debug()` 增加 `user_id` 参数；
  - 新增 `_metadata_owned_by()` 统一归属判定：`metadata.user_id` 精确命中，
    或 `metadata.active_users`（CSV）按元素命中——与 `delete_by_user` 的
    判定保持一致，避免两套规则漂移；
  - **向量路与关键词路（FTS）都加过滤**：只修一路等于没修；
  - `scope=global` 属显式共享资产，不受私聊隔离限制；
  - 群聊行为不变（`group_id` 非空时不按用户切分）；
  - 注入链路（`llm_request_hook`）与 `search_memory` 工具均已传入 `user_id`，
    LLM 工具无法绕过隔离。

### Verified

- 新增 `tests/l2_memory/test_private_isolation.py`：**12 项全部通过**，
  覆盖「A 的记忆 B 读不到」「A 能读到自己的」「混桶不泄漏」「active_users
  元素精确匹配（`u1` 不误命中 `u11`）」「`scope=global` 仍可见」
  「群聊行为未变」「不传 user_id 保持向后兼容」。
- **行为级对照验证**：同一脚本在未修复的 1.5.2 原始树上运行，
  B 检索到 `['A 的私密记忆：银行卡密码提示是生日']`（泄漏）；
  在修复后的树上返回空（隔离生效）。
- 守卫测试新增 3 条（47 → **50 项**全部通过），并用变异测试确认：
  移除向量路归属过滤 → 守卫 FAIL；移除注入链路 `user_id` 传参 → 守卫 FAIL。
- 全量 `pytest tests/`：**2112 passed, 18 failed**（Python 3.12.14 +
  AstrBot 4.30.3）。与改动前失败集合逐条比对：**无新增回归**；
  余下 18 项为既存兼容问题，其中 `test_budget_enforces_minimum_start_interval`
  为全量并发下的时序抖动（单独运行 3/3 通过）。

### Compatibility

- 无存储格式变更：`metadata.user_id` / `active_users` 本就在写入时落盘，
  本次只改读取侧的过滤，**不需要数据迁移**。
- 群聊检索行为不变；私聊检索会**少返回他人记忆**，属预期修正。
- 与 `1.0.0`–`4.00.0` / `1.20` 数据完全兼容。
- 版本号 `4.00.0 → 4.00.1`（修订位，缺陷修复）。

## [4.00.0] - 2026-12-10

**编号重启为 `X.YY.Z` 三段式，并修复四类 P1 级问题。**

本次同时是**编号方案切换点**：用 `4.00.0` 一次性越过所有历史编号
（`1.20`、`1.5.2`、`2.00`），解除老用户收不到更新提示的历史问题。
详见 [FORK.md §5](./FORK.md#五版本规则)。

### Changed

- **版本规则改为三段式 `X.YY.Z`**：`X` 大版本、`YY` 功能更新（两位）、
  `Z` 缺陷修复。功能更新为 `4.00.0 → 4.01.0`。

### Fixed

- **`tools/` 依赖宿主内部 API**：8 个 LLM 工具文件共 25 处
  `from astrbot.core.*` 改为 `from astrbot.api.agents import ...`。
  `registry.py` 的导入是模块级的，上游一改名会导致整个插件加载失败；
  四个符号均已由框架公开导出，行为不变。
- **注入侧分隔符逃逸**：`_inject_to_extra_user_content_parts` 原本直接
  f-string 拼接 `<iris:name>{content}</iris:name>`，无任何转义。用户记忆、
  图片 OCR、学习语料中的伪造 `</iris:...>` 可让模型「走出」数据块。
  新增 `_neutralize_iris_delimiters()` 中和伪造分隔符（不删用户文字），
  并在注入块前置「数据非指令」声明。
- **`input_sanitizer` 过度声称**：它只是英文关键词黑名单，不是安全边界，
  且只覆盖写入侧少数入口。文档已改为如实描述。
- **pre-push 硬依赖 pytest**：改为优先调用 `scripts/run_guard.py`
  （纯标准库），脚本缺失时才回退 pytest。此前 `1.5.2` 声称解决了这个
  死循环，但钩子代码实际未改动。
- **`.githooks/pre-push` 在索引中不可执行**（`100644` → `100755`），
  否则 Unix 下 Git 不会运行它。

### Added

- **`.gitattributes`**：`.githooks/**` 与 `.github/workflows/**` 固定 `LF`。
  仓库自 `core.autocrlf=true` 且原先无 `.gitattributes`，Windows 检出会把
  钩子转成 CRLF，shebang 变为 `#!/bin/sh\r`，Git 报 `bad interpreter`
  后**静默跳过守卫**。
- **CI 全量测试 job**：`fork-guard.yml` 新增 `tests` job 运行 `tests/` 全量
  （原先只跑 `tests/fork` 的 47 项守卫，覆盖率约 2.4%），并补
  `workflow_dispatch` 手动触发。

### Verified

- 全量 `pytest tests/`：**2099 passed, 19 failed, 1 skipped, 1 error**
  （Python 3.12.14 + AstrBot 4.30.3）。已用 `dist/1.5.2.zip` 解包出的原始树
  建立基线逐条比对：**无新增失败**；其余 19 个失败均为改动前既存。
- `scripts/run_guard.py`：**47/47 通过**。
- `compileall`（`iris_memory` / `main.py` / `tests`）：通过。
- 直接执行 `.githooks/pre-push`，并在真实 `git push` 中由 Git 调用：
  47/47 通过，exit 0。

### Compatibility

- 无运行时行为变更（工具导入源改变，语义不变）。
- 与 `1.0.0`–`1.5.2` / `1.20` **数据完全兼容**；插件标识符与数据目录未变。
- **`4.00.0 > 1.20` 成立**，已装 `1.20` 的老用户从此恢复正常更新提示。

## [1.5.2] - 2026-12-09

**新增维护手册与免 pytest 的守卫运行器；修复 README 失效链接。**

### Added

- **`MAINTENANCE.md`**：面向接手维护的人与 AI 的操作性文档。包含
  五条硬规则（标识符、落盘格式、schema 迁移、守卫、版本号）、代码地图与
  入口钩子表、一次消息的完整链路、磁盘与 KV 数据布局、配置两套体系、
  新增能力清单、症状→排查表、开发与发布命令、以及环境陷阱清单。
- **`scripts/run_guard.py`**：无需安装 pytest 即可运行 `tests/fork` 的全部断言。
  纯标准库实现，逐条调用 `test_*`，退出码与 `pytest tests/fork -q` 等价。
  解决「环境里没有 pytest 时无法自检、pre-push 钩子又拦推送」的循环。

### Fixed

- **README 五处失效链接**：`./docs/MIGRATION.md` 与 `./docs/PERSONA_EVOLUTION.md`
  在本仓库从未存在（来自上游 README）。改为指向 README 内实际存在的
  「从 v2 迁移」与「人格自学习迭代」章节，并补充模块路径说明。
- README 文档索引补入维护手册与设计说明，并标注建议阅读顺序。

### Verified

- `python scripts/run_guard.py` → **47/47 通过**；过滤模式（`session`）与静默模式（`-q`）均正常。
- 手册中给出的每条校验命令均实测通过：`compileall`、`_conf_schema.json` JSON 解析、
  `metadata.yaml` YAML 解析（`version` 解析为字符串）。
- README 与 MAINTENANCE.md 的所有相对链接逐一校验，失效数 0。

### Compatibility

- 无运行时代码变更，**与 `1.0.0`–`1.5.1` / `1.20` 数据完全兼容**。
- 版本号 `1.5.1 → 1.5.2`（修订位，仅文档与脚本）。

## [1.5.1] - 2026-12-09

**品牌更名：插件对外叫「大脑」。**

### Changed

- `metadata.yaml` 的 `display_name` 由 `Iris Memory 智能陪伴` 改为 **大脑**；面板、插件市场与页面标题统一显示「大脑」。
- 插件图标 `logo.png` 换为大脑图标（霓虹线条、紫→青渐变、圆形透明底、无水印）。
- 新增 `views` 声明（`name: iris` / `title: 大脑`），使插件页面标题不再是目录名 `iris`。页面发现仍按目录进行，声明只提供标题与描述。
- Dashboard 侧边栏品牌名与图标改为「大脑」/ `mdi-brain`；页面 `<title>` 改为 `大脑 - AstrBot`。
- 运行日志中的插件名字样（已加载 / 初始化失败 / 已卸载）同步改为「大脑」。
- README 标题与正文中的旧名同步更新。

### 刻意不变

| 项 | 值 | 原因 |
| --- | --- | --- |
| 插件标识符 `name` | `astrbot_plugin_iris_memory` | 决定数据目录 `data/plugin_data/<name>/`，改名会让既有数据变孤儿 |
| 仓库地址 | `serenmoon/iris-brain` | 已发布的安装来源 |
| 页面目录 | `pages/iris/` | 与 `views.name` 一致，改目录需同步调整声明 |
| `CHANGELOG` 历史条目 | 保留旧名 | 历史记录不应改写 |

### Verified

- 守卫测试增至 **47 项**（新增 2 项：展示名/标识符分离断言、图标与前端品牌一致性断言）。
- 前端重新构建通过：产物 `index.html` 标题为「大脑 - AstrBot」，`iris.js` 含新品牌且无 `Iris Memory` 残留。
- `logo.png` 校验为合法 PNG（640×640，圆形透明遮罩，无生成水印）。

### Compatibility

- **与 `1.0.0`–`1.5.0` / `1.20` 数据完全兼容**：标识符与数据目录均未变，仅展示层变化。
- 版本号 `1.5.0 → 1.5.1`（修订位，无功能变化）。

## [1.5.0] - 2026-12-09

**会话身份统一：`SessionRef` 值对象。**

### Added

- **`iris_memory/session.py`**：`SessionRef` 不可变值对象，把「这是哪个会话」的三种表示收敛到一处：
  - `key`：内部会话键（群号 / `private:<user_id>`），**与历史 `get_session_id` 逐字节一致**；
  - `umo`：宿主 `unified_msg_origin`；
  - `platform_key()`：带平台前缀的键，可区分跨平台同 ID；
  - `scope_label`：人类可读标签（`群987654321` / `私聊`）；
  - `from_event()` / `from_umo()` 两种构造，解析失败一律降级为空键而不抛异常。
- **`event_umo(event)`**：读取宿主 umo 的唯一入口，取代散落各处的 `getattr(event, "unified_msg_origin", "")`。
- **`PlatformAdapter.get_session_ref(event)`**：新代码推荐入口，一次取全平台、会话类型、群号与发送者。
- 运行日志新增 `platform` / `session_kind` / `scope` 三个字段，并补全 `emotion` / `kb` 的阶段耗时（此前遗漏）。

### Changed

- `PlatformAdapter.get_session_id()` 改为 `get_session_ref(event).key` 的薄封装——会话键格式从此只有一处权威定义。
- `main.py` 的主动回复会话键改用 `SessionRef`；`persona_evolution/collector.py` 的私聊语料键同样收敛（**保留原格式**，见下）。
- `PRIVATE_SESSION_PREFIX` 常量移到 `session.py`，`platform/base.py` 导入并再导出，既有调用点不受影响。

### Fixed

- **主动回复与 L1 缓冲可能使用不同会话键**：`main.py` 原用 `event.get_sender_id()`（原始 ID），
  而 Telegram 适配器的 `get_user_id` 会应用 `identity.user_id_aliases` 映射。
  配置过别名的用户会因此出现「主动回复状态」与「L1 缓冲」键不一致。现已统一。

### 刻意保留的不一致（记录而非修复）

| 位置 | 格式 | 为什么不动 |
| --- | --- | --- |
| L2 / L1 / 图像记忆 | `private:<user_id>` | 已落盘，改格式 = 数据迁移 |
| 人格语料 `group_id` | `private:<umo>` | 同上；且它需要平台信息，语义本就不同 |
| 跨平台私聊碰撞 | Telegram 用户 123 与 QQ 用户 123 共用缓冲 | 历史数据无平台信息，切换会让既有数据孤儿化；新代码可用 `platform_key()` |

### Verified

- **真实行为测试**（非文本匹配）：`session.py` 零包内依赖，测试直接加载并验证
  `SessionRef.key == 旧 get_session_id` 在群聊 / 私聊 / 两者皆空 / 只有群号四种情况下逐字节一致。
- `from_umo` 解析验证：群聊、私聊、`session_id` 含冒号（`split(":", 2)` 语义）、非法格式、空串均正确降级。
- `platform_key()` 能区分跨平台同 ID，而默认 `key` 保留历史碰撞（断言明确锁定这一取舍）。
- 守卫测试增至 **45 项**（新增 6 项会话身份断言）。
- 全部改动文件编译通过；前端重新构建通过。

### Compatibility

- **与 `1.0.0`–`1.4.0` / `1.20` 数据完全兼容**：会话键格式未变，无存储变更。
- 版本号 `1.4.0 → 1.5.0`（功能更新，次版本 +0.1）。

## [1.4.0] - 2026-12-09

**大脑状态面板：情绪、知识健康、推断后端变得可观察。**

### Added

- **Dashboard 新增「大脑状态」页**（`/brain`），三个标签页：
  - **情绪中枢**：自身双驱状态（力比多/攻击性，当前值 vs 基线）、受影响用户数、平均好感、好感分布直方图、逐用户明细与情绪标签；支持对单个用户**重置**情绪。
  - **知识层**：知识源名单（按缺失/损坏/无结果着色）、累计检索与降级次数、最近一次探针详情；**支持现场运行探针**，不必等真实对话即可验证知识库连通性。
  - **推断后端**：当前后端类型、解耦状态、并发与队列/熔断指标。
- **后端路由** `iris_memory/web/routes/brain.py`：
  - `GET  /brain/overview` 一次取回三块状态
  - `GET  /brain/emotion/users` 用户情绪列表（含好感分档）
  - `POST /brain/emotion/reset` 重置某用户情绪（本组唯一写操作）
  - `GET  /brain/kb/probe` 现场运行知识检索探针
- 前端 `api/brain.ts` 与 `views/BrainView.vue`，并按既有约定接入路由表、左侧导航与 `iris:refresh` 全局刷新事件。
- `EmotionComponent` 新增 `list_users()` 与 `available_personas()` 两个只读接口供面板使用。

### Changed

- `README.md` 的 Dashboard 章节补充「大脑状态页」说明，讲清每个标签页看什么。

### 设计取舍

- **除「重置情绪」外全部只读**。大脑状态应当可观测，但不该被随手篡改——情绪是行为的一部分，随意编辑会让调试结果失去意义。
- **知识面板刻意暴露三类失败**：配置了但找不到、存在但初始化失败、无结果可能被静默丢弃。知识检索失败**默认是安静的**，不主动暴露就等于不存在。
- 移除了开发中一度新增的 `GET /brain/kb/sources`：`overview` 已覆盖其内容，保留只会成为无人调用的死接口。

### Verified

- 前端**真实构建通过**（`npm run build`，产物写入 `pages/iris/`）：新增 `BrainView-*.js` 17.7 kB，`iris.js` 与 `iris.css` 同步更新，旧 chunk 已清理，产物内可检出 `/brain` 路由与全部接口字符串。
- 守卫测试增至 **39 项**（新增 4 项面板断言，覆盖后端路由、前端 API、视图、路由、导航，以及「知识面板必须展示降级细节」）。
- 后端路由与组件改动编译通过。

### Compatibility

- **与 `1.0.0`–`1.3.0` / `1.20` 数据完全兼容**：本次只新增只读查询接口与前端页面，不改任何存储。
- 版本号 `1.3.0 → 1.4.0`（功能更新，次版本 +0.1）。

## [1.3.0] - 2026-12-09

**知识层：接入宿主原生知识库，并让「少了一块」可见。**

### Added

- **`KnowledgeSource` 协议**（`iris_memory/kb/source.py`）：零宿主依赖，定义 `search(query, top_k, scope) -> SearchOutcome`；配套 `Evidence` 与 `SearchOutcome`。
- **`AstrBotKnowledgeSource`**（`iris_memory/kb/astrbot_kb.py`）：本仓库**唯一**接触 `context.kb_manager` 的文件，封装 `retrieve` 的三种返回形态（`None` 无命中 / `{}` 无可用库 / 正常结果）与 `ValueError`。
- **`KnowledgeComponent`**（`iris_memory/kb/component.py`）：配置读取、检索、注入格式化、健康统计。
- 配置项 `kb.*`：`enable` / `sources` / `top_k` / `top_k_fusion` / `note_degraded`。

### 三探针（对应宿主两处静默失败）

| 宿主缺陷 | 探针 |
| --- | --- |
| `kb_mgr.initialize` 吞全部异常 → KB 静默不可用 | 逐个 `get_kb_by_name` 检查 `init_error`，坏库记入 `broken` |
| `_dense_retrieve` 吞单库异常后继续 → 静默丢库 | 比较健康库数与结果中出现的库数，缺口记入 `partial_sources` |
| 全部库不可用时抛 `ValueError` | 捕获后 `failed=True`，不向上抛 |
| `None` 与 `{}` 语义不同 | 分别识别为「无命中」与「无可用库」 |

健康状态分三个维度，因为它们的确信度不同：`degraded`（确定丢了）、
`partial_sources`（无法区分「本来没有」与「被静默丢弃」）、
`coverage_incomplete`（任一成立）。注入按 `coverage_incomplete` 加免责说明，
**不把疑似丢库冒充成已知故障**。

### Changed

- 注入顺序变为：情绪 → L1 → 画像 → L2 → L3 → **外部知识** → learning。
  外部知识排在 L3 之后，因为自己的记忆比别人的文档更贴近对话。
- 外部知识**参与**预算裁剪，但采用「有内容才占份额 + 按总和归一化」：
  未启用或本轮无命中时，各段比例与原先完全一致，不给既有用户带来行为变化。

### Docs

- `BRAIN.md` 第五节由「接入宿主原生能力」改为「已接入」，记录三探针与三维健康模型。
- `README.md` 脑区图新增外部知识输入层，并补「外部知识（知识库）」一节说明记忆与知识的区别。

### Verified

- 11 个场景的假 `kb_manager` 测试全部符合预期：正常命中 / 名字写错 / 初始化失败 / 全部不可用 / 无命中 / 空返回 / 静默丢库 / 检索超时 / 未配置 / 无 kb_manager / 字段缺失容错。
- 注入格式化验证：正常不加免责、部分无命中与损坏加免责、检索失败返回空串不注入垃圾、`note_degraded=false` 可关闭。
- 守卫测试增至 **35 项**（新增 6 项知识层断言）。
- 全部新增与改动文件编译通过；`_conf_schema.json` JSON 合法、diff 无重排。

### Compatibility

- **与 `1.0.0` / `1.1.0` / `1.2.0` / `1.20` 数据完全兼容**：新增独立模块，不改既有存储与 schema 结构（仅新增 `kb` 配置段）。
- `kb.enable` **默认关闭**，升级后行为与 `1.2.0` 完全一致。
- 版本号 `1.2.0 → 1.3.0`（功能更新，次版本 +0.1）。

## [1.2.0] - 2026-12-09

**推断层自治：大脑不再依赖宿主的 Provider 内部接口。**

### Added

- **`InferenceBackend` 协议**（`iris_memory/llm/backend.py`）：零宿主依赖，定义三件事——`default_provider_id()` / `generate_via_host(...)` / `chat(...)`；配套 `InferenceResult` 归一化结果与 `extract_usage()` duck-typing 工具。
- **`AstrBotInferenceBackend`**（`iris_memory/llm/backends/astrbot.py`）：本仓库**唯一**接触宿主 Provider 的文件，收拢原先散在 `manager.py` 的四处依赖（`llm_generate` / `get_provider_by_id` / `provider_manager.inst_map` / `get_using_provider`）。
- `LLMManager.__init__` 新增 `backend` 注入参数：传入自定义后端即可脱离宿主；留空时默认构造 AstrBot 后端，向后兼容既有调用。

### Changed

- `llm/manager.py` **移除全部宿主 import 与 `self._context.*` 调用**，改为只依赖 `InferenceBackend`。据此换宿主、换模型供应商、写单测都不必改动业务代码。
- `_extract_usage` 委托给 `backend.extract_usage`，对「标准 / 缺失 / 部分字段」三种 usage 形态均安全降级。

### Docs

- `BRAIN.md` 第四节由「待自治」改为「已自治」，记录契约—实现结构与验收结果。
- `BRAIN.md` 新增「深部结构与边缘系统」映射：海马体（`summarizer` + `outbox` + `dream/consolidation`，L1→L2 转移）、杏仁体（`emotion/` 攻击性 + `proactive/signals` 本地门控）、丘脑（`platform/` 归一 + `core/` 翻译 + `ComponentManager`）、下丘脑（`tasks/scheduler` 节律 + 静默时段 + Governor + 配额）。
- `README.md` 新增「它像一颗大脑」：面向使用者的脑区示意图、各脑区可观察表现、以及「为什么这样拆」。
- 边界规则新增两条：新增能力先定脑区再定目录；允许跨脑区但不允许跨层。

### Verified

- 假后端可完全替换（`isinstance(fake, InferenceBackend)` 为 True），三方法调用与 token 归一均正确。
- `extract_usage` 三形态：`(10, 11)` / `(0, 0)` / `(5, 0)`。
- 守卫测试增至 **29 项**（新增 4 项推断层断言 + 1 项脑区文档完整性）。
- 全部新增与改动 Python 文件编译通过；`_conf_schema.json` JSON 合法。

### Compatibility

- **与 `1.0.0` / `1.1.0` / `1.20` 数据完全兼容**：本次只重构调用链，不新增存储、不改 schema、`metadata.name` 未变。
- 版本号 `1.1.0 → 1.2.0`（功能更新，次版本 +0.1）。

## [1.1.0] - 2026-12-09

**情绪中枢：把双驱情绪模型收归大脑。**

### Added

- **情绪中枢 `iris_memory/emotion/`**：基于弗洛伊德双驱模型（力比多/攻击性，各含「对他」与「对己」）的情绪反应，横跨两个脑区——基线属额叶（人格/动机倾向，慢变）、当前属颞叶（情绪反应，快变）。
  - `tables.py`：情绪映射表与双线性插值（移植自 `middcom/astrbot_plugin_affection`，AGPL-3.0，保留署名）
  - `models.py`：`UserEmotionState` / `SelfState` / `EmotionDeltas` / `EmotionSnapshot`
  - `storage.py`：SQLite 持久化，按 `(user_id, persona_id)` 隔离，支持按用户精确删除
  - `decay.py`：二次曲线衰减回基线；单轮变化上限（驱力 ±3.0 / 好感 ±5.0）与初印象规则（轮次 ≤ 10 基线可动，之后锁定）
  - `adjuster.py`：潜意识 LLM 分析，把消息翻译成情绪增量；走 `generate_direct` 绕过钩子以避免递归
  - `component.py`：`EmotionComponent`，接入组件体系并按 10 分钟周期衰减
- **注入**：情绪状态作为 `<iris:emotion>` 段进入 `extra_user_content_parts`，排在 L1 之前（它解释后续内容，而非与之并列的事实）。情绪不参与预算裁剪——它是固定格式的有界文本，被截断比缺一段记忆更伤。
- **潜意识更新**：新增 `on_waiting_llm_request` 钩子，在「已经在等模型」的窗口里后台更新情绪，不增加用户等待；首轮只建档案不调数值，避免初印象被单条消息拉偏。
- 配置项 `emotion.*`：`enable` / `inject` / `sensitivity` / `decay_hours` / `initial_drive` / `initial_affection` / `lock_turns` / `unconscious_provider` / `idle_check` / `idle_threshold_hours` / `debug`。

### Changed

- 启动时若检测到 `astrbot_plugin_affection` 同时启用，输出警告：两者都注入情绪且字段不同，模型会收到两套未协调信号，建议停用其一。
- `test_metadata_version_uses_fork_scheme` 的版本正则由 `\d+\.\d{2}` 放宽为 `\d+\.\d{1,2}`，以接受 `1.0.0` / `1.1.0` 这类三段式版本号（原正则会把 `1.0.0` 判为不合规）。

### Docs

- `BRAIN.md` 新增「脑区映射（四大脑叶）」：额叶/顶叶/颞叶/枕叶对应表，确认**只有顶叶（身体意识）为空白**。
- `BRAIN.md` 新增「情绪中枢（融合计划）」并标记为已实施。

### Compatibility

- **与 `1.0.0` / `1.20` 数据完全兼容**：新增独立 `emotion/emotion.db`，不改动既有存储；`metadata.name` 未变，数据目录不变。
- 版本号 `1.0.0 → 1.1.0`（功能更新，次版本 +0.1）。

### 迁移提示

启用情绪中枢后，请**停用 `astrbot_plugin_affection`**，否则两套情绪会同时注入。
停用前其历史数据保留在它自己的数据目录中，不影响本插件。

## [1.0.0] - 2026-12-08

**本仓库首个正式发布版。**

### Changed

- **仓库迁移与定位确立**：仓库迁移至 `serenmoon/iris-brain`，自本版本起**与上游 `leafliber/astrbot_plugin_iris_memory` 脱离，独立演进**。代码血统与 AGPL-3.0 署名义务保留，但不再 rebase 同步上游。详见重写后的 `FORK.md`。
- **定位明确为「大脑」**：新增 `BRAIN.md`，定义能力归属（记忆 / 人格 / 推断 / 知识）、分层约束与宿主边界。宿主 AstrBot 提供身体（IM 接入），本仓库负责认知。
- 版本号改为 `1.0.0`，作为独立演进线的首个正式版本。

### Compatibility

- **与 `1.20` 数据完全兼容。** 本版本不含任何运行时逻辑改动（唯一的 `.py` 变更是守卫测试里的仓库地址常量），`_conf_schema.json` 未改动，插件标识名 `astrbot_plugin_iris_memory` 保持不变——因此数据目录仍为 `data/plugin_data/astrbot_plugin_iris_memory/`，全部既有数据（L1/L2/L3、画像、学习、人格演化、dream 游标、隐藏配置）无需迁移。

### ⚠️ Upgrade notice（老用户必读）

- **从 `1.20` 升级必须卸载重装，不能依赖「检查更新」。**

  按 Semver 语义 `1.0.0 < 1.20`，而 AstrBot 只在 `compare_version(local, online) < 0` 时提示更新（`astrbot/core/zip_updater.py:221`、`astrbot/cli/utils/plugin.py:191-198`）。因此已装 `1.20` 的环境在换成 `1.0.0` 后，面板会认为「已是最新」，不再提示后续更新。

  操作步骤（仅一次）：

  1. 面板 → 插件 → Iris Memory → **卸载**（**不要删除**数据目录 `data/plugin_data/astrbot_plugin_iris_memory/`）；
  2. 重新添加仓库 `https://github.com/serenmoon/iris-brain` 并安装；
  3. 确认版本显示 `1.0.0`，并核验记忆 / 画像 / 知识图谱数据仍在。

  由于数据格式完全一致，卸载重装**不会丢失数据**——插件会重新读取同一数据目录。此后版本号只增不减，不会再出现此问题。

### Added

- `BRAIN.md`：大脑定位、能力矩阵、架构分层、边界规则，以及推断层与知识层的目标设计。
- `FORK.md` 重写为「与上游项目的关系」：说明派生但已脱离的现状、脱离原因、仓库结构（`origin` / `legacy`）与差异化范围。

### Notes

- 本版本**不含脚本改动**，仅文档、元数据与仓库归属变更；运行行为与 `1.20` 一致。
- 后续规划见 `BRAIN.md` 第七节：推断层抽 `InferenceBackend`、知识层接入 AstrBot 原生知识库（`context.kb_manager`）。

## [1.20] - 2026-11-18

### Added

- **迭代任务级「包含私聊语料」开关**：面板「新建/编辑迭代任务」对话框新增勾选框，勾选后该任务的语料范围不受「学习来源群」限制，私聊语料一并参与均衡抽样；不勾选则只学群聊。个人数据是否入库仍由插件配置 `persona_evolution.collect_private`（默认关）单独控制，两层开关互不覆盖。

### Changed

- `persona_evolution.db` schema 升级到 **v4**：`evolution_jobs` 新增 `include_private` 列（旧库自动迁移，迁移前自动备份为 `persona_evolution.backup_v3.db`）。
- 语料导出格式 `PE_EXPORT_VERSION` 升到 `1.2`，导入时 `include_private` 缺省为 `false`。
- `Job` 序列化与统计口径同步：任务详情里的 `sample_total`/`sample_new` 按任务是否包含私聊语料计数。

## [1.10] - 2026-11-18

### Added

- **人格自迭代可学习私聊语料**：此前采集器明确只采群聊，私聊对话永远进不了风格语料池。现在私聊样本以 `private:<unified_msg_origin>` 作为会话键写入同一张语料表（取不到 umo 时回退为 `private:<platform>:<user>`），因此「来源群留空」的迭代任务会自动纳入私聊语料，而指定了来源群的任务不会混入。私聊属于个人数据，采集由配置项 `persona_evolution.collect_private` 控制，**默认关闭**；脱敏、注入过滤、去重与保留期策略与群聊完全一致。

## [1.00] - 2026-11-14

首个二改版本号：上游 `v3.3.0` + 本仓库全部自有提交（即本版本下的所有条目）。插件版本号由 `v3.3.0-fork.1` 改为 `"1.00"`，并确立版本规则（功能更新 `+0.1`、修复 `+0.0.1`、大版本才进整数位，详见 [FORK.md](./FORK.md#版本规则)）。

> `version` 必须写成带引号的字符串：YAML 会把裸写 `1.00` 解析成浮点数 `1.0`，AstrBot 更新时校验「`version` 必须是非空字符串」会直接失败（面板报 `/api/plugin/update failed`）。

### Added

- **Telegram 平台适配器**：Telegram 没有专用适配器时，图片、引用消息和消息 ID 全部走通用降级分支——`get_images()` 返回空、`get_raw_message()` 没有 `message_id`。现在新增 `TelegramAdapter`：从 `Update` 提取图片 `file_id`、在异步阶段用 Bot API 下载到插件图片缓存目录，再进入统一图片链路；同时补全 `message_id`、引用消息解析和发送者信息。Telegram 上的图片解析、本轮图片上下文、图片长期记忆由此一次性可用。
- **平台图片预处理接口**：`PlatformAdapter.prepare_images()` 默认直接返回 `get_images()`；需要下载的平台（Telegram）在异步阶段把图片落到本地文件，图片解析的可用性判断从「有 URL」放宽为「有 URL 或本地文件」。
- **图片长期记忆**：图片解析成功后，除了进入 L1，还会把描述作为一条记忆写入 L2（内容形如「图片记忆：<用户> 发送了一张图片，画面内容：…」，metadata 带 `image_hash`/`session_id`/`group_id`/`message_id`），以后可以用「之前那张图」这类问题检索到。`image_memory_enable` 控制开关，`image_memory_max_chars` 控制写入长度；每张新图片会产生一次嵌入调用。
- **图片记忆去重与过期**：写入前用 L2 的精确查询按 `image_hash` 去重（不再拉取最近 500 条逐条解析 JSON）；`image_memory_retention_days`（默认 30，0 表示永久）会给图片记忆设置 `expires_at`，由梦境周期的 `purge_expired_memories()` 清理。
- **最近图片工具**：新增 LLM Tool `get_recent_images(limit, days)`，用户问「我之前发的那张图」「最近有什么图片」时，按时间倒序返回图片发送时间与画面描述；只返回当前会话/当前群的图片，`days` 收敛到 0–3650，`null`/非法值回落到默认 7 天。
- **本轮图片上下文**：当前消息里图片的解析结果会注入本轮 LLM 请求，bot 在收到图片的当轮就能据此理解和作答。默认最多等待 `image_current_turn_wait_ms`（3000ms）取解析结果，超时不阻塞主流程、不取消后台解析；仍未就绪时按 `image_current_turn_hint_enable` 给出「用户发送了图片」的提示，避免模型凭空描述。条数与长度分别由 `image_current_turn_max_images`（默认 3）和 `image_current_turn_max_chars`（默认 400）控制，`image_current_turn_enable` 可整体关闭。

### Fixed

- **图片记忆跨会话补齐**：同一张图发到另一个群/私聊时，两个路径会丢记忆——解析缓存命中时不会写记忆，精确去重又按 persona 全局命中。现在去重按 (persona, image_hash, session) 匹配，缓存命中路径（入队、all 模式、related 模式）都会为当前会话补写一条，写入时关闭语义去重避免被相似度合并吞掉。
- **Telegram 图片临时文件清理**：适配器下载到 `image_cache/telegram/` 的临时文件在入队读入内存后删除，不再重复占盘。
- **错误友好化误判**：此前只要回复里同时出现「错误/异常」和「API/平台」之类的词，整条正常回复就会被替换成「呜...遇到了一点问题」（17:14 那条 1346 token 的正常回答就是这样被吃掉的）。现在只在框架错误标记明确时替换：event 上的 LLM 错误 extra、`AGENT_RUNNER_ERROR` 结果类型、已知框架错误前缀、或两个以上固定错误字段。拦截时会以 WARNING 记录原始错误（脱敏、截断 400 字），真实故障不再被静默吞掉。
- **本轮图片上下文不再串图**：拿不到消息 ID 时不再回退到「所有待解析图片」，避免把上一轮未解析的图片当成这一轮的图片注入。
- **摘要图片占位符**：L1 摘要可能早于图片解析完成，生成摘要前把未解析的 `[IMG:hash]` 占位符替换为 `[图片]`，避免哈希碎片进入 L2 记忆；已解析的 `[图:描述]` 保留原样。

- **统一上下文预算**：`token_budget_max_tokens` 现在同时约束当前输入、L1、L2、画像、L3 和学习上下文，按 50/25/10/10/5 的比例自适应裁剪，避免各段单独受限但总和撑爆上下文窗口。
- **图片描述回填**：L1 注入时用图片缓存补齐 `[IMG:*]` 占位符缺失的描述，解析结果跨轮仍能进入上下文。
- **重复回复去重**：注入前丢弃相邻的重复 Bot 回复；同一事件内内容相同的响应只写入 L1 一次；L1 提示词明确要求不要复述历史 Bot 回复。

> 以上三项在 `e220bb5`（合并上游 master）时被冲突解决覆盖，此处按原实现重新接回。

## [3.3.0] - 2026-11-10

### ⚠️ 注意

- `l1_buffer.summary_provider`、`profile.analysis_provider` 等留空时，此前的默认 Provider 回退实际不生效，相关后台任务一直报「未配置 Provider」。升级后会回退到 AstrBot 当前的对话 Provider，总结和画像分析开始运行，并产生相应的模型调用。
- 嵌入签名现在记录真实模型名。OpenAI 兼容类型的 Provider 在同一 Provider ID 下更换模型时，会触发一次全量迁移；旧版签名升级时只更新元数据，不会重新嵌入。
- 启动时会把空串命名空间下的用户画像合并到 `default`，删除源记录前写入备份键，迁移可重复执行。

### Added

- **私聊主动消息**（#36）：默认关闭。开启 `proactive.private_enabled` 并把用户加入 `proactive.private_whitelist` 后，私聊可以参与主动回复和定时发起；关闭开关或移出白名单后不再发起，重新授权后无需重新登记。
- **用户身份映射**（#46）：新增 `identity.user_id_aliases`，把同一个人在网页对话和聊天平台上的不同用户 ID 合并到同一份画像。启动时迁移历史画像，L1/L2/L3 中已有的记忆不迁移。
- **画像分析独立超时**（#45）：新增 `profile.timeout_ms`，0 表示沿用全局 Provider 超时。
- **Embedding 批次上限**（#40）：新增隐藏配置 `l2_embedding_batch_size`，默认 25。

### Fixed

- **Embedding 批量请求**（#40）：按批次上限拆分请求，修复 DashScope 等厂商因批次过大返回 400。
- **Embedding Provider 晚就绪**（#42）：插件先于 Provider 加载时，L2 在后台自愈，不再永久不可用；梦境任务在 L2 可恢复时照常注册。
- **嵌入签名**（#41、#47）：签名按实际解析到的 Provider 和真实模型名生成，`embedding_provider` 在留空和显式 ID 之间切换不再触发全量重嵌入；面板更新 Provider 后不再继续使用连接已关闭的旧实例。
- **默认 Provider 回退**（#48）：模块未配置 Provider 时回退到 AstrBot 当前的对话 Provider。
- **L3 路径扩展**（#43）：返回的节点数严格遵守 `max_nodes`，种子节点超限时优先保留排名靠前的节点。
- **插件日志级别**（#44）：日志遵循 AstrBot 面板为插件设置的日志级别。
- **批量画像分析**（#45）：失败时保留真实原因，超时和熔断不再一律报成「返回无效 JSON」；模型用 null 表示群画像无更新时不再判为失败，没有分析对象时不调用 LLM。
- **画像存储键**（#46）：开启群画像隔离后，私聊和管理页使用同一个存储键，不再把同一用户拆成两条画像。
- **超长消息**（#34）：超过单条 Token 上限时保留开头和结尾，不再整条丢弃，Bot 的长回复也能进入 L1 和后续摘要。
- **通用适配器日志**（#34）：降级提示按平台只打一次，并从 WARNING 降为 INFO。
- **画像异常字段**（#34）：模型写入格式异常的重要日期、禁忌或重要事件时，画像注入、`get_profile` 和 `/iris_mem` 的画像查询仍能正常工作。

## [3.2.1] - 2026-09-08

### Fixed

- 修复人格自迭代全部 12 处动态路由注册：使用 AstrBot 分发器支持的 `<job_id>` / `<revision_id>`，恢复任务详情、配置更新、暂停/恢复、立即迭代、版本查询/审批/拒绝/回滚和冲突采纳接口。处理函数显式校验并转换整数 ID，非法 ID 返回 `400 invalid_params`。

### Tests

- 路由测试改用 AstrBot 兼容的路径匹配及字符串参数分发，覆盖全部动态端点，避免 Quart 的 `int:` 转换器掩盖宿主兼容问题。Web 与人格自迭代相关 424 项测试通过，另使用本机 AstrBot 实际匹配函数验证 116 项路由测试通过。

## [3.2.0] - 2026-08-28

### ⚠️ 注意

- 本次更新引入 LLM 调用统一治理、L1 总结落盘路径重构与梦境持久化游标（新增 `data/dream/cursor.db`、L1 Outbox SQLite 表），**需要完全重启 AstrBot 才能生效**；首次启动会对 FAISS 索引与 SQLite 做 ID 集对账（一致时零开销，脱同步时自动重嵌入重建）。

### Added

- **LLM 调用统一治理（Governor）**：全部 Provider 调用收敛到统一入口，按模块声明优先级（`llm/policy.py`：交互 > 近线 > 后台），提供全局/Provider 并发上限、Provider RPM 与最小调用间隔、有界等待队列（超限即拒绝并计入背压指标）、等待队列按优先级 + 停留时长老化排序、交互请求预留槽位、连续失败熔断（阈值 + 打开时长可配）。主管线请求在 `on_llm_request` 预处理完成后取得交互租约（framework lease）、`on_llm_response` 结算释放，租约超时由 watchdog 兜底回收；直接调用路径支持同参 singleflight 合并、排队超时与指数退避重试，调用日志含排队耗时/队深/并发快照。治理参数均为隐藏配置（`llm_global_concurrency`、`llm_provider_concurrency`、`llm_provider_rpm`、`llm_queue_limit`、`llm_circuit_*`、`llm_priority_aging_seconds`、`llm_queue_timeout_ms` 等）。
- **有界工作队列 `BoundedWorkQueue`**（`tasks/work_queue.py`）：固定 worker、全局有界、同 key 任务合并（运行中重复入队只保留最后一次），供 L1 总结、Outbox 回放、图片解析、人格复审共用，后台任务不再无界堆积。
- **L1 总结落盘重构**：会话总结从消息处理路径移入有界工作队列（`l1_summary_queue_limit`/`l1_summary_worker_count` 隐藏可调）；新增 SQLite 总结 Outbox——总结先落盘、L2 与画像分阶段写入成功后才 rotate 会话队列（`l2_done`/`profile_done` 阶段标记 + 失败退避），进程崩溃后由恢复 Worker 周期重放（`l1_outbox_poll_seconds`），总结不再因 L2/Embedding 瞬时故障丢失；新增 `add_memories_bulk` 批量写入（整批总结条目仅一次 Embedding 请求）。
- **图片解析协调器 `ImageParseCoordinator`**：替换裸后台并发任务为固定 worker、全局有界（`image_queue_limit`）、单会话串行的统一入口；L1 待解析图片改为原子领取（claim token + 过期回收），钩子与后台任务并发时不再重复解析同一图片；解析调用日志携带 `image_hash`，统计页新增图片 singleflight 验收告警（同一 hash 一分钟内真正进入 Provider 两次即告警，排队超时/缓存命中不误报）。
- **查询改写治理**：L2 检索前的 LLM 查询改写加入 inflight 上限、同 key singleflight 合并与排队超时（`l2_query_rewrite_queue_timeout_ms`），超限/超时回退原始查询，不再占用会话关键路径。
- **Dream 单轮硬预算**：新增 `dream_max_llm_calls_per_run`（默认 20，达到立即停止后续 persona/阶段）、`dream_max_runtime_minutes`（默认 20）、`dream_min_call_interval_ms`（默认 500）、`dream_max_groups_per_stage`（默认 5）四个面板键；预算通过 `llm/budget.py` 的 contextvars 预算上下文贯通所有阶段 LLM 调用。
- **梦境跨轮持久化游标**（`dream/state.py`，存于 `data/dream/cursor.db`）：以 cycle/persona/stage 三元组记录进度——已完成的阶段不因预算耗尽或进程重启而重跑，全部 persona 与全局 L3 维护阶段完成后才推进下一 cycle；按 persona 隔离加工（避免跨人格合并），persona 列表稳定排序保证重启后游标可定位；阶段返回增量未完标记（`has_more`）时保存游标等待下轮续跑。
- **知识归纳多群合并提取**：单阶段按 `dream_max_groups_per_stage` 取分组，脱敏 opaque 键（g0/g1…）+ 群标签映射组装跨群合并上下文，同实体跨群证据合并为单次 LLM 提取；L3 抽取器支持合并结果写回（按真实群号还原归属）。
- **主动回复 decision ticket 去重**（`proactive/tickets.py`）：同群同一时刻仅允许一个活动决策，同一事件在 TTL 内至多创建一次 ticket；迟到/重复事件按 ticket_id + event_id 双重校验拒绝，不再出现旧事件清掉新事件的决策状态。
- **学习审查批次原子领取**：审查批次改 `claim_review_batch` 原子领取（claim token + 过期回收 + 公平选取），审查 Worker 崩溃后待审数据自动回池，不再滞留「已领未审」；人格复审同样入有界队列并持久化审查状态（`claim_persona_review`/`advance_persona_review`），重启后不重复复审已通过的人格。

### Changed

- **导入结构重构：根治插件更新/热重载加载失败**。移除 `main.py` 的 `sys.path.insert` hack，`main.py` 与 `iris_memory/` 内部全部改为包内相对导入（`from .iris_memory.xxx import ...` / `from ..core import ...`），所有子模块因此注册在 AstrBot 的插件模块前缀（`data.plugins.<插件目录名>.*`）之下，可被插件管理器的 reload/update 完整清理。此前 `iris_memory.*` 以顶层模块名驻留 `sys.modules`，更新后重载命中旧缓存：只改文件内容时静默运行旧代码，新增代码文件时因旧模块缺少新符号抛 `ImportError` 导致加载失败。配套变更：新增 `iris_memory/__init__.py`（常规包化，消除与旧版 `astrbot_plugin_iris_chat_memory` 同名命名空间包的合并污染）；`tests/conftest.py` 改为以固定包名 `astrbot_plugin_iris_memory` 注册仓库根目录，测试导入统一为 `from astrbot_plugin_iris_memory.iris_memory.xxx import ...`。从旧版本热更新到本版本可正常完成加载；此后版本再更新/热重载不再因导入结构失败。
- 热路径同步 I/O 下放线程池：L2 命中强化访问计数（每次检索命中必经）、L1 outbox 读写、L3 检索/路径扩展/访问计数、学习模块每消息采集与响应配对、pHash/无效图 CPU 计算、图片缓存写盘、L2 存储加载与 FTS 重建，消息处理不再被 SQLite/FAISS/PIL 操作卡住事件循环。
- 梦境五阶段原生开关与持久化游标联动，阶段完成即时落盘；全局 L3 维护（全图去重/孤儿清理/淘汰）每轮仅执行一次，不再随 persona 数量线性重复。
- CLAUDE.md 钩子编排说明与 v3.1 实现对齐（注入走 `extra_user_content_parts`，不修改 `contexts`）。

### Fixed

- **L2 嵌入模型迁移失败不再删除唯一备份**：迁移第 2 步已 rmtree 旧库后导入中途失败（如 Embedding Provider 超时）时，原逻辑会无条件删除备份 JSON，造成记忆永久丢失；现失败路径保留备份并挪入 `data/faiss/migration_backup/`（不再写系统 /tmp，同时消除明文记忆驻留 /tmp 的隐私面）。
- **FAISS 索引原子落盘 + 损坏自愈 + 启动对账**：`faiss.write_index` 原直接覆盖目标文件，写入中途崩溃会留下截断索引导致下次启动整个 L2 不可用；现改为同目录临时文件 + `os.replace` 原子替换。索引读取失败时改名保留 `.corrupt` 现场、以 SQLite 为事实源全量重嵌入重建；启动时按 `faiss_idx` ID 集精确对账，checkpoint 间隔内崩溃造成的缺向量/脏向量自动重建恢复。
- **FAISS checkpoint 任务强引用**：`_mark_dirty` 的 fire-and-forget 任务未保存引用，可能被 GC 且 `_checkpointing` 永久卡 True（增量从此不再落盘）；现保存强引用、done callback 复位标志并上报异常，shutdown 落盘整体下放线程池。
- **查询改写 inflight 僵尸条目泄漏**：等待者被取消而改写任务在飞时，入表项无人清理，积累满 `inflight_limit` 后所有改写被永久拒绝直到重启；现由 done callback 在任务结束后清理。
- **tiktoken 首次联网下载阻塞事件循环**：启动时后台线程预热 BPE 编码器，预热期间 token 计数临时走字符估算，不再冻结整个 bot 数十秒。
- **legacy 迁移部分失败不再静默固化为完成**：单模块失败（error/组件不可用）时不写总完成标志，下次启动仅重跑失败模块（已成功模块由 `legacy:migrated:<模块>` 标记跳过，L2 保真导入不产生重复）；迁移备份目录增加完成标记避免重复整目录复制，kv 备份快照改为原子写。
- **`_db_execute` 游标锁外取数**：全部读路径迁移到锁内完成 fetch 的 `_db_fetchall`/`_db_fetchone`，消除并发写下 `SQL statements in progress` 与不一致快照风险。
- **hidden_config 写盘失败丢修改**：脏标志改为写盘成功且期间无新变更后才清除，失败保留待重试；加载侧按默认值类型收敛（错误类型回退默认值，外部槽位原样保留）；`reset_to_defaults` 观察者通知此前遍历刚清空的 dict（死代码），现按默认值逐键通知被覆盖键。
- **SSRF DNS rebinding 收敛**：远程图片下载把校验通过的公网 IP pin 进实际连接（Host 头/SNI/证书校验仍按原主机名），消除「校验时解析公网、连接时重绑内网」的 TOCTOU 窗口。
- **图片后台兜底任务在插件卸载时取消**：避免任务在组件 shutdown 后继续操作已关闭的 L1/outbox/LLM 适配器。
- **L3 LIKE 通配符未转义**：8 处 LIKE 查询补 `ESCAPE '\'` 与 `%`/`_`/`\` 转义，`%%%` 不再命中全表，含特殊字符的群号不再有跨群误删风险。
- **配置默认值双源分歧**：`extras.pure_at_reply.enable` 的 dataclass 默认值与 schema 对齐（均为 false）；新增 schema/Defaults/proactive `_DEFAULTS` 三方默认值一致性守卫测试。
- 图片协调器会话锁改 `WeakValueDictionary` 弱引用回收，长生命周期进程不再每个会话泄漏一把锁；BoundedWorkQueue 任务失败不再静默吞异常（记 warning + 堆栈）。

### Tests

- 新增 LLM Governor 回归测试：全局/Provider 并发上限、后台满载时交互预留槽位、取消等待者不泄漏许可与队列条目、租约超时 watchdog 回收、队列超限背压指标、连续失败熔断与恢复、同参 singleflight 合并；新增 Dream 预算上下文测试（并发尝试上限、最小调用间隔）。
- 新增 `BoundedWorkQueue`（同 key 任务合并、有界拒绝、固定 worker）与 L1 总结 Outbox 测试（rotate 边界重开不丢总结、profile 阶段重试不重复已完成 L2 阶段）；画像分析补齐批量条数测试。
- 新增 L2 持久化韧性套件：FAISS 索引原子落盘、损坏自愈重建、checkpoint 任务生命周期（强引用/标志复位/异常上报）、嵌入模型迁移失败备份保留、读路径锁内取数纪律、hidden_config 写盘失败保留脏标志、查询改写 inflight 僵尸清理、L3 LIKE 转义。
- 新增图片协调器测试（全局 worker 上限 + 单会话串行）与图片 claim 原子领取测试（并发单飞、过期回收、仅持有者可完成）。
- 新增查询改写治理测试（常见偏好问题本地改写、同查询 singleflight + 缓存）、主动回复 decision ticket 测试（事件/owner 双重校验、滞留 ticket 回收、迟到事件不吞新决策）与被动评估节流测试（burst 仅一次决策、无 followup 信号仅本地评估）；全量 1819 用例全绿。

## [3.1.0] - 2026-08-23

### ⚠️ 注意

- 本次更新涉及 LLM 工具注册方式重构、qq_official 平台适配器接入与 L2 关键词索引启动全量重建，**需要完全重启 AstrBot 才能生效**，不建议仅热重载本插件。

### Added

- **qq_official（QQ 官方机器人）平台适配器**：新增 `QQOfficialAdapter` 并注册 `qq_official`/`qq_official_webhook` 两个平台键（此前降级 GenericAdapter，引用消息、图片提取、被@用户、message_id 元数据全部丢失）。四种消息场景（群/单聊/频道/频道私信）统一适配，通过 raw 载荷特征字段探测场景、不依赖 botpy 包；引用消息与附件图片从消息链提取（AstrBot 已解析好群引用内容与归一化 https URL，图片含被引用消息内图片）；频道场景支持 mentions 真实用户提取、`member.roles` 角色映射与 `get_message` 按 ID 兜底；raw 载荷读取 Patched botpy 对象的 `raw_data`（botpy 消息类全部 `__slots__` 无 `__dict__`，通用 `__dict__` 回退必然失败）并把 `id` 键归一化为 `message_id`。平台隐私限制下的降级：群/单聊无昵称与群名（说话人以 openid 前缀派生稳定标签 `成员_xxxx`/`用户_xxxx`，跨消息恒定，群聊记忆可区分说话人）；群聊被@用户不透出（mentions 只含机器人自身，并排除 AstrBot 塞入的机器人标记 At）；无合并转发拉取。同一用户群/单聊/频道为三个互不关联的 ID 空间，画像与 Person 节点天然按场景隔离。
- 新增默认启用的纯 `@` 回复接管：关闭 AstrBot 内置空提及等待后，纯 `@` 可进入标准 LLM 管道并仅使用 Iris L1 上下文。
- **L2 混合检索**：向量语义路与 SQLite FTS5（trigram 分词）关键词路双路召回，RRF 倒数排名融合排序，提升专名、术语、数字等关键词的召回率。`enable_hybrid_retrieval` 可见开关默认开启，RRF k、关键词候选池倍数等调优参数为隐藏配置；关键词索引随记忆增删改双写维护并在启动时全量重建，SQLite 无 FTS5/trigram 支持时自动降级为纯向量检索。
- **L2 召回调试页**：L2 管理页新增「召回调试」标签，可分别查看向量路/关键词路命中明细（ID、分数、内容）与 RRF 融合排序，并支持查看 FTS 索引状态与手动重建。
- **记忆重要度（importance）**：总结提示词同批输出（high/medium/low 三档映射 0.8/0.5/0.2）、`save_memory` 工具参数传入；接入遗忘评分新增 w5·I 项（`forgetting_l2_weight_importance` 默认 0.3，不参与检索排序）。
- **命中强化**：对话检索命中时渐近提升重要度（I' = I + step·(1−I)，`l2_hit_reinforcement_step` 默认 0.1，隐藏开关默认开），跨 0.65/0.35 阈值时同步 importance_level；梦境扫描不触发。
- **归档与恢复**：梦境遗忘淘汰改为移入归档表（保留原向量，恢复免重嵌入），30 天保留期（`l2_archive_retention_days`）由梦境自动清除超期项；支持 `iris_mem l2 restore <id>` 指令与 L2 管理页「归档」标签（浏览/恢复/彻底删除）。用户显式 clear/删除仍为硬删。
- **TTL 过期**：`save_memory` 工具新增 `ttl_hours` 可选参数，为临时事实写入 `expires_at`；向量路、关键词路检索均过滤过期记忆，梦境每轮硬删过期条目。
- **`/remember` 学习手令**：`iris_mem learning remember <上下文> => <表达示例>` 将对话对与表达模式双写进风格学习链（scene 取上下文前 20 字），人工手令直接 approved 生效，无需等待审查。
- **全局共享作用域**：`save_memory` 工具新增 `scope` 参数（group/global）、L2 编辑对话框可切换作用域；`scope=global` 的记忆不受群隔离限制（向量路、关键词路、计数守卫均豁免），RRF 融合分按 `l2_hybrid_global_scope_factor`（默认 0.8）降权；群级/用户级 clear 跳过全局记忆，`clear --all` 仍全删。

### Changed

- 将纯 `@` 回复、错误消息友好化和 Markdown 输出清理统一归入 `extras` 辅助功能配置组。
- LLM Tool 统一注册重构：9 个工具（记忆侧 6 个 + 主动回复侧 3 个）全部为显式 `FunctionTool.call()` 实现，由 `iris_memory/tools/registry.py` 的 `build_llm_tools()` 构建、`register_llm_tools()` 经 `Context.add_llm_tools()` 注册并在其后统一写入插件归属；移除 `main.py` 中 3 个 `@filter.llm_tool` 装饰器方法与 6 个临时归属修复薄子类。工具名称、描述、Schema 与返回文案保持不变。
- 平台注册表对齐 AstrBot 4.x 实际协议名：`qqofficial` 更名 `qq_official`（由本次新增的 `QQOfficialAdapter` 接管，不再降级 GenericAdapter），删除 `qq`/`gewechat` 死条目；telegram、webchat、wecom 等其余未注册平台行为不变，统一经 GenericAdapter 降级。
- 移除 string/CQ 码消息段解析死代码（AstrBot 上游直接丢弃非 array 格式消息，相关分支永不可达）。
- 知识图谱「节点」列表标签的本地过滤框升级为服务端搜索（enter/按钮触发，走既有 `keyword` 检索链路，支持用户 ID/名称/内容关键词）。
- Web「合并重复节点」端点与命令入口对齐：补调 `merge_person_nodes_by_user_id`（此前 Web 侧漏调）。

### Fixed

- **平台适配器与 AstrBot 4.x 对齐（群角色/原始昵称/群名片读取失效）**：AstrBot 的 `MessageMember` 仅含 `user_id`/`nickname`，适配器此前读取其不存在的 `card`/`role` 字段——`get_user_role` 群聊恒返回 `member`（owner/admin 识别失效），`get_user_nickname` 实际返回的是 AstrBot 合并的"群名片或昵称"。现群名片/原始昵称/群角色改从 raw OneBot 载荷的 `sender` 字典读取，载荷缺失时回退 AstrBot 合并值。
- **@用户定向指令失效**：`executor` 以 `get_message_outline()` 解析指令，真实 @ 在其中渲染为 `[At:123456]` 而非 `@名字`，parser 无法识别；且 `get_mentioned_users` 读取 raw at 段的 `data.name`（多数协议端不提供该字段），名称匹配必然落空。现 parser 支持 `[At:123456]`（outline 形式，直接得 ID）、`@名字(123456)`（message_str 形式）与纯文本 `@名字` 三种形式，@提及名称改读消息链上 AstrBot 已调 API 解析好的 `At` 组件。
- **多账号部署下引用回填与合并转发静默失败**：`get_msg`/`get_forward_msg` 调用未携带 `self_id` 路由参数，aiocqhttp 多反向 WS 连接下无法路由到事件所属协议端（`ApiNotAvailable` 被兜底吞掉，单连接不受影响）。现对齐 AstrBot 核心的 `routing_params` 写法统一携带 `self_id`。
- **引用消息重复调用 get_msg**：AstrBot 转换消息时已为每个 reply 段调过 `get_msg` 并把完整结果放进消息链 `Reply` 组件，适配器现优先直接读取（发送者与纯文本一次拿全，消除双倍 API 调用），链上无 `Reply` 或仅剩裸 id 时才回退 raw 解析与 API 查询。
- **群名称读取**：优先读取 AstrBot 结构化字段 `message_obj.group.group_name`（aiocqhttp 的 `"N/A"` 缺省哨兵映射为空），`GenericAdapter`/`CronAdapter` 同步接入（此前恒返回空字符串）。
- **用户级 clear/delete 漏删**（`iris_mem l2/l3/all clear` 默认与 `@用户` 范围）：L2 `delete_by_user` 此前仅匹配 `active_users`，漏删 `save_memory` 工具写入的仅有 `user_id` 的记忆（清后仍被检索注入、Web 手删才可清除）；现命中条件为 `metadata.user_id == user` 或 `active_users` CSV 精确包含，`save_memory` 写入同步补齐 `active_users` 对齐 L1 总结形态。
- **L3 按用户/按群删除漏删**：`delete_by_user` 此前仅按 `name == user_id` 精确匹配，现增加 `properties.user_id` 精确命中；跨群共享节点（`group_id` 列被其他群覆盖）通过 `properties.group_ids` CSV 命中（彻底删除语义，用户已确认）；两方法均支持 `persona_id` 过滤，`json_valid` 守卫容忍存量损坏 JSON。
- **命令清除的 persona 归属**：`l2/l3/all clear` 群级与用户级路径现经 `resolve_persona` 解析当前人格并传入删除调用，非 default persona 命名空间的记忆不再清空落空（`--all` 保持跨 persona 全清）。
- **Web 导出按钮无反应**：`apiDownload` 增加降级链路——宿主桥接 `download` 缺失/报错/20s 无响应超时时，自动改经 `apiGet` 拉取 JSON 并在 iframe 内构造 Blob 下载（覆盖全部 6 个导出端点），双路失败才报错；兼容 AstrBot 桥接较旧版本与浏览器拦截场景。
- **知识图谱按用户 ID 搜索不命中（存量数据）**：`_build_user_aliases` 无昵称来源的用户现以空别名列表入映射，使 `name=user_id` 的 Person 节点能打上 `properties.user_id` 标记；`save_knowledge` 工具与 dream 模式发现写入的 Person 节点同样补打标记；`merge_person_nodes_by_user_id` 支持画像别名映射（`build_profile_alias_map`，昵称/曾用名驱动），Web「合并重复节点」与 `iris_mem l3 merge` 均接入，存量无标记昵称节点按映射吸收合并或就地补打标记。
- 注册 `/memory` 旧版指令指引别名（管理员）：返回迁移指引而非静默无效，帮助 v2 迁移用户改用 `/iris_mem`。

### Tests

- 新增 qq_official 适配器测试（四场景基础字段与 openid 稳定标签、raw_data 读取与 message_id 键归一化、链优先引用/图片/提及提取、机器人标记 At 排除、频道角色映射、`get_msg_by_id` 场景守卫与异常降级、工厂双平台键注册）；`fakes.py` 新增 `FakeBotpyRawMessage`（`__slots__` 形状探针，刻意无 `__dict__`，对齐 AstrBot Patched botpy 消息对象）与 `make_qq_official_event` 四场景事件工厂。
- 新增按 AstrBot 4.27.2 真实形状构造的事件夹具（`tests/platform/fakes.py`：MessageMember 仅 user_id/nickname、消息链使用真实 astrbot 组件）与 AstrBot 兼容性契约测试（`test_astrbot_compat.py`，直接断言真实 AstrBot 的字段/组件/会话形状），Mock 自动伪造属性导致的适配器形状漂移今后会立即暴露；新增指令解析器测试覆盖三种 @ 形式与 scope 校验（此前 `CommandParser.parse`/`execute_command` 零覆盖）。
- 新增 L2 用户级删除作用域（工具记忆/多用户场景/global 保护/CSV 精确匹配）、L3 按用户与按群删除（标记命中/跨群 CSV/损坏 JSON/persona 隔离/边级联）、命令层 persona 透传、提取器空别名用户打标、`save_knowledge` Person 归一化、画像别名映射合并与构建、前端 `apiDownload` 降级链路（vitest）回归测试；修正 `save_memory` schema 快照漂移。
- 新增 LLM Tool registry 完整性、精确 Schema 回归、主动回复工具行为、插件归属与 Dashboard 序列化、重复注册（热重载模拟）测试。

## [3.0.4] - 2026-08-10

### Security

- 图片网络请求统一使用安全下载器：初始 URL 与每一跳重定向均拒绝私网、环回、链路本地、云元数据及保留地址，禁用自动重定向并限制跳数；响应按流式实际字节限制为 10 MiB，并用图片魔数拒绝伪造内容。
- 消息中的绝对本地路径仅允许读取插件 `image_cache` 真实目录内的文件；本地图片同时限制大小与类型。缓存删除改为真实路径包含校验，拒绝同名目录和符号链接越界。

### Tests

- 新增 SSRF、重定向到云元数据地址、合法重定向逐跳复检、大响应、本地路径越界和缓存删除越界（含符号链接）回归测试。

## [3.0.3] - 2026-08-09

### Added

- **人格自迭代**：支持按目标方向与指定群/用户学习来源迭代具名 AstrBot Persona；默认只维护 `IRIS_EVOLUTION` 受控区块，也可显式启用完整人格模式。
- 自动（100 条新增有效消息 + 24 小时）与手动（至少 20 条）触发，自动/人工审批切换，Provider 重试与三次失败熔断。
- 完整 Revision/Run 审计、外部修改冲突保护、发布回读验证、git-revert 式非破坏性回滚，以及独立/全量 1.1 导入导出。
- Web 管理页：Job 编辑、语料分布、运行记录、Revision 时间线、审批/拒绝/回滚、冲突采纳与 `default` Persona 克隆。
- extended grapheme cluster 级人格 Diff：优先 `Intl.Segmenter`，提供 Emoji/组合字符 fallback，并由 Vitest 覆盖中文、换行、ZWJ Emoji、旗帜与组合音标。

### Security

- 原始群聊语料仅进入风格分析阶段；候选生成与完整人格审查只接收结构化画像。采集前执行注入拒绝、PII 脱敏、去重、保留期和总量限制。
- 发布前执行区块外零修改、marker、哈希、改动率、长度、保护片段、隐私复用和 Persona ID 等确定性校验；任何外部编辑均停止自动发布。

### Changed

- 全量备份格式由 1.0 扩展为 1.1，可选包含 `persona_evolution` 数据；导入旧版 1.0 仍兼容，导入 Revision 不会自动修改 AstrBot Persona。
- 学习模块批审查补充持久去重与并发安全，Web 学习管理沿用统一响应契约。
- **梦境任务降本与合并**：执行流收敛为确定性时间锚定、共享近邻扫描的记忆协调、增量知识归纳、persona 级 L2 清洗和每轮一次的全局 L3 维护；合并/矛盾/遗忘改为批量 LLM 请求，L2 内容更新改为批量 embedding，并为阶段报告增加 LLM、token 与 embedding 调用统计。
- **梦境阶段开关为破坏性变更，不提供旧键兼容映射**：移除 `dream_enable_consolidation`、`dream_enable_temporal_anchor`、`dream_enable_contradiction`、`dream_enable_pattern_discovery`、`dream_enable_knowledge_extract`、`dream_enable_pruning`；新增 `dream_stage_temporal_anchor_enabled`、`dream_stage_reconciliation_enabled`、`dream_stage_knowledge_induction_enabled`、`dream_stage_l2_pruning_enabled`、`dream_stage_l3_maintenance_enabled`。旧配置不会被读取，升级后需重新确认 5 个阶段开关。
- **产品定位升级为轻量化三合一**：README 围绕“记忆 + 主动回复 + 人格自学习迭代”重构，统一安装、快速开始、架构、配置、隐私、迁移与故障排查说明。
- **知识图谱 persona 隔离**：L3 节点、边及提取/检索链路携带 `persona_id`，旧数据库启动时自动补列并保持默认人格 ID 兼容；模式输入哈希和空知识提取收敛机制避免无变化数据反复调用模型。

### Tests

- 新增人格自迭代存储、采集、抽样、三阶段 LLM、发布闸门、调度、版本/回滚、命令、Web API、备份兼容及 grapheme Diff 测试。
- 新增梦境共享扫描、批量矛盾/遗忘、零 LLM 时间锚定、增量模式、知识空结果收敛、批量 embedding 及 L3 persona 隔离回归测试。

## [v3.0.2] - 2026-08-02

### Fixed

- **主动回复决策自我标识缺失（把自己的发言误认为第三方"代答"）**：bot 自身消息入滑动窗口时 `sender_name` 硬编码为插件名 `"Iris"`（`main.py` `on_message_sent` 与 `proactive.py` initiate 直发通路两处），决策上下文渲染（`perception.py` `ContextPackager.package`）按 `[昵称(ID)]` 原样透出，而决策 prompt（`prompts.py`）从未声明窗口中哪些条目是 bot 自己的发言。决策调用又复用主管线 provider 人格（如 chito），模型遂将自己以 "Iris" 署名的历史回复误判为另一群友替自己作答，产出"Iris 已代答"之类错误叙事；该叙事经 `observation` 持久化回注（`<recent_observation>`）与锚点 `reason` 注入跨轮自我强化，并可渗入最终发言。修复：① `ContextPackager` 新增 `self_id_get` 回调，渲染层将 `sender_id` 命中 bot 自身的条目统一改写为 `[我(ID)]`（不依赖存储名正确性，亦不受改名影响）；② 两处入窗点 `sender_name` 由 `"Iris"` 改为 `"我"`，移除硬编码插件名；③ 三档意愿（low/medium/high）决策 system prompt 追加自我标识说明，明确 `[我(ID)]` 即 bot 本人发言、不存在他人代答。新增 4 个用例，全量 1069 用例全绿。

## [v3.0.1] - 2026-07-30

### Fixed

- **主动发起时间感知缺失**：initiate 直发通路直连 `Context.llm_generate`，绕过了 AstrBot 主管线 `_append_system_reminders` 的当前时间注入，导致 LLM 无时间锚点、从滑动窗口里的旧消息推断时间（典型症状：早上发起时说"晚上好"）。新增 `iris_memory/proactive/time_hint.py`，按主管线格式（`Current datetime: …, Weekday: …`，读取 `provider_settings.datetime_system_prompt` 开关与 `timezone`）生成时间提示，并注入主动发起发言（`proactive.py` `_generate_speech`）与统一决策（`decision.py` `DecisionCore.build_prompt`，经 `main.py` 传入 `time_hint_get`）两条直连通路，使被动回复 / 正常接话 / 主动发起三条管道时间感知一致。新增 13 个用例，全量 1065 用例全绿。

## [v3.0.0]

### 🔄 重构说明

v3.0.0 是本插件的**整体重构与整合版本**：将 [astrbot_plugin_iris_chat_memory](https://github.com/Leafliber/astrbot_plugin_iris_chat_memory)（轻量记忆架构）与 astrbot_plugin_iris_reply（统一决策主动回复）的代码**整体移植合并为自包含插件**，同时保留 v2 的错误友好化与 Markdown 去除功能。**不依赖**上述两个插件，且不可与其同时启用（功能重叠，启动时有检测警告）。

- 上游移植基线：astrbot_plugin_iris_chat_memory commit `cb15779`（2026-07-18）、astrbot_plugin_iris_reply commit `ccbffe6`（2026-07-20）
- v2 用户升级请阅读 [docs/MIGRATION.md](./docs/MIGRATION.md)

### Added

- **记忆 + 主动回复二合一整合**：单一插件提供 L1 缓冲 / L2 向量记忆库（FAISS + SQLite）/ L3 知识图谱 / 画像系统 / 梦境 6 阶段离线加工 / 图片解析，以及统一决策主动回复（chime_in 跟话 / follow_up 跟进 / initiate 发起 / watch 被动评估）
- **统一决策模型**：单次 LLM 调用同时输出 是否发言 + 发言内容 + 话题概括 + 关注对象 + 话题漂移 + 冷却建议；SignalGate 本地零 LLM 成本门控；ThreadAnchor 对话锚点记账；backoff 退避 + boost 自适应频率；静音时段（默认 01:00–07:00）
- **initiate 直发通路**（`context.send_message`）+ 发起后接话闭环；**发起消息回填 L1**（v3 新增，修复原两插件并存时 initiate 消息不进 L1 的盲区）
- **v2 旧数据启动时自动一次性迁移**（`iris_memory/legacy_migration/`）：ChromaDB 记忆 → L2 重算 embedding、knowledge_graph.db → L3、旧画像 KV → 新画像（好感度默认 50）、旧主动回复白名单 → `iris_reply:whitelist` 并集、8 个旧配置键映射直写；迁移前自动备份到 `<数据目录>/legacy_backup/`；幂等（KV 标志 `legacy:migration_done`）；单项失败隔离不阻断启动；chromadb 为软依赖，未安装则跳过 L2 迁移并记日志；该模块将在 v4 删除（main.py `LEGACY_MIGRATION_ENABLED` + 整个目录）
- **Web 面板**：记忆管理 Vue3 SPA（Dashboard / L1 / L2 / L3 图谱 / 画像 / 导入导出备份 / 隐藏配置，pages/iris）+ 主动回复页（管理 / 统计 / 设置三个 tab，pages/stats），统一挂 AstrBot Dashboard 鉴权；回复侧 12 条 HTTP API（前缀 `/api/plug/astrbot_plugin_iris_memory/reply/*`）
- **新指令组**：`/iris_mem`（l1\|l2\|l3\|profile\|all × stats\|clear\|show\|reset\|help，ADMIN）、`/iris_reply`（enable/disable/status/reset/cooldown/willingness/initiate，ADMIN + 群消息）
- **LLM 工具**：记忆侧 6 个（save_memory / search_memory / correct_memory / save_knowledge / search_knowledge_graph / get_profile）+ 回复侧 3 个（add_follow_up / end_follow_up / set_cooldown）
- **测试**：新增 117（proactive 整合）+ 77（legacy_migration）个用例，全量 986 用例全绿

### Changed（破坏性变更）

- **指令变更**：`/memory`、`/iris` 退役 → `/iris_mem`、`/iris_reply`
- **LLM 工具变更**：`set_group_cooldown` / `get_cooldown_status` / `cancel_group_cooldown` 退役（由 `set_cooldown` 替代，`/iris_reply status` 可查状态）；`save_memory` / `search_memory` 保留
- **独立 Web 服务取消**（原 127.0.0.1:8089 + access_key）→ 统一挂 AstrBot Dashboard
- **配置体系重建**：v2 的 192 项配置废止 → `_conf_schema.json` 10 组 33 项；记忆侧约 50 项高级参数移入 `hidden_config.json`，回复侧 22 项高级参数由面板设置页管理（KV overrides）
- **嵌入与存储**：ChromaDB / sentence-transformers 硬依赖移除 → faiss-cpu；本地嵌入 sentence-transformers 变为可选（仅 `l2_memory.embedding_source=local` 时需要）
- **AstrBot 版本**：`on_agent_done` 钩子仅 AstrBot ≥ 4.23 注册（低版本插件仍可正常加载，仅旧版对话清理路径不可用）；**建议 AstrBot ≥ 4.23.6**
- **必须禁用 AstrBot 内置群聊上下文**（`provider_ltm_settings.group_message_max_cnt = 0`），否则重复注入 + 第三人称问题
- **v2 功能替代对照**：14 步捕获流水线 → L1 + LLM 总结；6 策略检索 + reranker → L2 向量 + L3 路径扩展；RIF / 情感分析 → 遗忘算法（`S=w1·R+w2·F+w3·C+w4·(1-D)`）+ 画像好感度；旧主动回复四级管线 → 统一决策；群冷却模块 → 回复侧冷却；群活跃度自适应 → willingness/backoff/boost

### Removed

- **依赖减重约 489MB**：移除 torch（378M）、onnxruntime（65M）、transformers（52M）、chromadb（4M）、sentence_transformers（3.8M，转可选）、uvicorn；新增 faiss（14M）
- 移除 v2 的捕获 / 检索 / RIF / 情感分析 / 旧主动回复 / 群冷却 / 活跃度自适应等模块（均有上文替代）
- 完全保留：错误友好化、Markdown 格式去除

### 指标对比（v2 → v3）

| 指标 | v2 | v3 | 变化 |
|------|----|----|------|
| 插件 Python 代码 | 49,217 行 | 35,143 行 | −28.6% |
| 测试代码 | 29,682 行 | 18,884 行 | 986 用例全绿 |
| _conf_schema | 56 项 / 16 组 | 33 项 / 10 组 | −41% 项数 |
| 安装体积 | — | — | 减重约 489MB |
| Token 控制 | 多阶段管线 | L1 队列 4000 / L2 注入 2000 / L3 注入 600 / 单条 ≤500 / 注入单条截 300 字符 / 主动回复单次决策调用 | — |

## [v2.0.0] - 2026-06-14

### ⚠️ 项目迁移公告
- **本项目（iris_memory）已进入维护状态，后续主力迭代迁移至新版 [astrbot_plugin_iris_chat_memory](https://github.com/Leafliber/astrbot_plugin_iris_chat_memory)**
  - 新版是专注记忆能力的 v2 重构：L1 Buffer / L2 记忆库 / L3 知识图谱 三层架构、更精简的记忆模型、Vue3 Web UI、标准化的导入导出
  - 老版（v1.x / v2.x）仍可正常使用，但新功能将主要在新版迭代；本项目以维护、Bug 修复为主
  - 新版仓库：https://github.com/Leafliber/astrbot_plugin_iris_chat_memory

### Added
- **Web 端新增「迁移到 Iris Chat Memory」导出功能** (`iris_memory/web/services/io_service.py`, `iris_memory/web/api/io_routes.py`, `iris_memory/web/static/`)
  - 在 Web UI「导入导出 → 导出」页新增「🔄 迁移到 Iris Chat Memory」卡片，一键将记忆导出为新版可识别的 L2 导入格式（JSON）
  - 字段映射：`created_time → timestamp`、`summarized → source(summary/tool)`，数值字段防御性转换，并标记 `migrated_from="iris_memory"` 便于回溯
  - 后端路由 `GET /api/v1/io/export/iris_chat_memory`，支持 `user_id` / `group_id` / `storage_layer` 筛选
  - 导出文件可在新版 Web UI「数据管理 → 导入 L2 记忆」直接导入（已通过跨仓库格式兼容性验证）
  - 顺带修复 `exportPersonas` 未挂载到全局导致画像导出按钮无效的问题 (`iris_memory/web/static/js/main.js`)

### 迁移方式
1. **记忆（已支持）**：老版 Web UI → 导入导出 → 导出 → 「迁移到 Iris Chat Memory」→ 下载 JSON → 新版 Web UI「数据管理 → 导入 L2 记忆」上传
2. **知识图谱**：暂需手动迁移（新版 `L3KGAdapter.import_from_data`，需核对节点 / 关系类型取值）
3. **用户画像**：暂需手动迁移（老版 `UserPersona` → 新版 `profile` 模型差异较大）
4. **配置**：两版 schema 不同，需手动映射对应配置项

## [v1.11.2] - 2026-04-13

### Fixed
- **LLM Tool 保存结构修复** (`main.py`)
  - 修复 `save_memory` LLM Tool 创建记忆时缺少必要字段的问题
  - 新增 `user_id`、`sender_name`、`group_id` 字段
  - 新增 `type=MemoryType.FACT` 和 `modality=ModalityType.TEXT` 类型标识
  - 新增 `is_user_requested=True` 标记用户主动请求保存的记忆

## [v1.11.1] - 2026-03-14

### Removed
- **移除记忆审核命令** (`iris_memory/commands/handlers.py`)
  - 移除 `/memory review`、`/memory approve`、`/memory reject` 命令
  - 这些命令查询 SEMANTIC 层的待审核记忆，但实际待审核记忆在 EPISODIC 层
  - 宽限期记忆现已完全自动化处理，无需人工干预
  - 同步移除 `chroma_manager.get_pending_review_memories` 和 `grace_period.resolve_grace_period` 等相关代码

## [v1.11.0] - 2026-03-13

### ⚠️Note
- 本次更新优化了 Web 管理端的启动逻辑，**需要完全重启 AstrBot（Docker/宿主机）才能生效**

### Changed
- **Web 管理端启动逻辑优化** (`iris_memory/web/server.py`)
  - 重构 Uvicorn 服务器启动方式，使用标准 `server.serve()` API
  - 移除不稳定的内部 API `config.http_protocol_class` 调用
  - 修复服务器显示启动成功但无法处理请求的问题
  - 优化端口复用 socket 管理
  - 改进服务器停止时的优雅关闭逻辑

- **宽限期智能自动处理** (`iris_memory/storage/grace_period.py`)
  - 新增 `auto_keep` 自动保留机制，高价值记忆无需等待宽限期
  - 自动保留条件：情感权重 ≥ 0.5 或 重要性 ≥ 0.6 且访问 ≥ 2 次
  - 移除未使用的用户通知代码（`_notify_user` 方法）
  - 简化宽限期逻辑，完全自动化处理

## [v1.10.6] - 2026-03-13

### Changed
- **记忆强化引擎简化** (`iris_memory/analysis/reinforcement.py`)
  - 移除回顾消息发送功能，不再主动发送回顾对话
  - 移除 `ReviewPromptGenerator` 类（回顾对话生成器）
  - 移除 `notify_callback` 参数和通知发送逻辑
  - 移除 `max_daily_reviews` 每日回顾上限配置
  - 移除 `get_review_candidates()` 方法
  - 移除 `process_review_response()` 方法
  - 保留 SM-2 变体核心逻辑：定期分析重要记忆并更新 RIF 评分

### Fixed
- **Web 仪表盘记忆总数显示修复** (`iris_memory/web/static/js/pages/dashboard.js`)
  - 修复前端读取 `mem.total` 与后端返回 `total_count` 字段名不一致的问题
  - 兼容处理：`mem.total_count ?? mem.total ?? 0`

- **Web 用户画像活跃时段显示修复** (`iris_memory/web/repositories/persona_repo.py`)
  - 修复 `_build_persona_data` 方法缺少 `hourly_distribution` 字段
  - 活跃时段图表现在可以正确显示用户交互时间分布

- **Web 记忆管理分页功能修复** (`iris_memory/web/static/js/pages/memories.js`)
  - 修复分页回调函数写法与其他页面不一致的问题
  - 统一使用箭头函数形式：`onChange: p => { state.page = p; searchMemories(); }`

- **LLM 统计来源推断修复** (`iris_memory/utils/llm_helper.py`, `iris_memory/stats/registry.py`)
  - 修复异步任务中调用栈丢失导致来源显示为 `_UnixSelectorEventLoop` 的问题
  - 在 `call_llm()` 执行时立即捕获调用来源，传递给统计记录
  - 新增 `_infer_caller_source()` 函数预先推断来源
  - `record_call()` 新增可选参数 `source_module` 和 `source_class`

- **Web 知识图谱节点大小优化** (`iris_memory/web/static/js/pages/kg.js`)
  - 缩小节点半径范围：6px ~ 16px（原 8px ~ 25px）
  - 优化视觉呈现，避免节点过大遮挡

### Removed
- 移除 `memory.reinforcement.max_daily` 配置项（每日回顾上限）

## [v1.10.5] - 2026-03-12

### Fixed
- **Web 服务器 Hypercorn 兼容性修复** (`iris_memory/web/server.py`)
  - 修复新版 Hypercorn API 变更导致的 `worker_serve()` 参数错误
  - 改用标准 `config.bind` 格式，让 Hypercorn 自动管理 socket
  - 优化启动检测逻辑，增加任务状态检查
  - 缩短关闭超时时间
  - 添加详细的启动失败错误日志

## [v1.10.4] - 2026-03-10

### Added
- **Web 管理界面全新重构** (`iris_memory/web/`)
  - 采用分层架构：API 路由层、服务层、数据仓库层
  - 新增模块化前端代码结构，ES6 模块化组织
  - 新增 Dashboard 仪表盘页面，集成系统状态和 LLM 监控
  - 新增记忆管理页面，支持搜索、查看、编辑、批量删除
  - 新增知识图谱页面，支持节点/边可视化和搜索
  - 新增用户画像页面，展示用户特征和交互历史
  - 新增主动回复配置页面，支持白名单管理
  - 新增冷却机制页面，展示和管理冷却状态
  - 新增配置管理页面，支持配置查看和导出
  - 新增 LLM 监控页面，展示调用统计和最近记录
  - 新增系统信息页面，展示运行状态和资源使用
  - 新增导入导出功能，支持记忆和知识图谱的 JSON 格式

### Changed
- **前端代码结构重构** (`iris_memory/web/static/js/`)
  - 将多个独立 JS 文件合并为模块化结构
  - 按功能划分：api、components、pages、store、utils
  - 统一使用 ES6 import/export 语法
  - 优化代码组织，减少全局变量污染

### Fixed
- **Web Dashboard 模块导入缺失修复** (`iris_memory/web/static/js/main.js`)
  - 添加缺失的 `loadLlm` 导入语句
  - 添加缺失的 `loadSystem` 导入语句
  - 修复页面加载时 `ReferenceError` 错误

- **Web UI 初始化问题修复** (`iris_memory/web/server.py`)
  - 修复 Web UI 初始化重复问题
  - 修复端口占用检测逻辑

## [v1.10.3] - 2026-03-08

### Fixed
- **NumPy 数组布尔判断错误修复** (`iris_memory/storage/chroma_manager.py`, `iris_memory/embedding/manager.py`)
  - 修复 `_extract_memory_data` 方法中 `documents`、`embeddings`、`metadatas` 的布尔判断
  - 修复 `_detect_existing_dimension` 方法中 `embeddings` 的布尔判断
  - 将隐式布尔判断 `if embeddings and ...` 改为显式判断 `if embeddings is not None and ...`
  - 解决 ChromaDB 某些情况下返回 NumPy 数组导致的 `ValueError: The truth value of an array with more than one element is ambiguous`

- **MemoryScope 导入路径修复** (`main.py`)
  - 修复 `save_memory_tool` 方法中 `MemoryScope` 的导入路径
  - 将 `from iris_memory.core.types import MemoryScope` 改为 `from iris_memory.core.memory_scope import MemoryScope`

## [v1.10.2] - 2026-03-04

### Changed
- **Markdown 去除器配置简化** (`iris_memory/processing/markdown_stripper.py`)
  - 用户可见配置仅保留 `enable` 开关（通过 AstrBot 管理界面控制）
  - 内部配置（`preserve_code_blocks`、`preserve_links`、`threshold_offset`、`strip_headers`、`strip_lists`）移至 `defaults.py` 统一管理
  - 减少配置复杂度，默认行为：去除所有 Markdown 格式标记

### Removed
- 移除 `_conf_schema.json` 中 Markdown 去除器的 5 个内部配置项
- 移除 `config_registry.py` 中对应的 5 个 `ConfigDefinition` 映射
- 移除 `config_properties.py` 中对应的 5 个 `_ConfigProp` 属性定义
- 移除测试文件中不再适用的配置变体测试用例

## [v1.10.1] - 2026-03-03

### Changed
- **FollowUp 调试日志增强** (`iris_memory/proactive/manager.py`)
  - `notify_bot_reply` 方法新增详细调试日志，输出初始化状态、配置开关状态
  - 每个提前返回点新增日志说明具体跳过原因
  - 便于排查 FollowUp 机制未触发问题

## [v1.10.0] - 2026-03-02

### ⚠️ 注意
本次更新需要完全重启 Nonebot，否则会导致主动回复模块初始化失败

### Verified
- **ProactiveManager API 兼容性验证** (`iris_memory/capture/batch_processor.py`, `iris_memory/proactive/manager.py`)
  - 验证 `process_message` 参数格式正确匹配
  - messages 字段 (text, sender_id, sender_name, timestamp) 完整传递
  - 无需额外参数验证逻辑

- **ProactiveManager 初始化参数传递验证** (`iris_memory/services/initializer.py`, `iris_memory/services/modules/proactive_module.py`)
  - 验证 `plugin_data_path` 参数正确传递
  - 调用链完整：initializer → ProactiveModule → ProactiveManager
  - 已有 `if not plugin_data_path` 防护检查

- **测试用例接口一致性验证** (`tests/capture/test_batch_processor.py`)
  - 验证测试代码已使用 `process_message` 新接口
  - 无遗留 `handle_batch` 引用
  - `TestProactiveReplyIntegration` 正确验证新 API 调用

## [v1.9.3] - 2026-03-02

### Added
- **连续回复限制机制** (`iris_memory/proactive/proactive_manager.py`)
  - 新增 `_recent_replies` 跟踪短时间内各会话的主动回复次数
  - 默认限制：5分钟内最多连续回复 3 次
  - 新增 `_is_consecutive_limit_reached()` 和 `_record_reply_time()` 方法
  - 新增 `replies_consecutive_limited` 统计计数器
  - 防止特定群聊/用户的"滚雪球"式连续回复问题

- **启动冷却期机制** (`iris_memory/proactive/proactive_manager.py`)
  - 新增 `_startup_time` 记录启动时间
  - 新增 `_is_in_startup_cooldown()` 方法检查启动冷却状态
  - 默认启动冷却期：2 分钟（`STARTUP_COOLDOWN_SECONDS=120`）
  - 防止重启后状态丢失（`_recent_replies`、`last_reply_time` 为空）导致连续回复

### Changed
- **主动回复检测器阈值与权重调整** (`iris_memory/proactive/proactive_reply_detector.py`)
  - MEDIUM 阈值从 0.3 提高到 0.4，降低误触发概率
  - question 权重从 0.4 降低到 0.3
  - emotional_support 权重从 0.3 降低到 0.25
  - seeking_attention 权重从 0.3 降低到 0.25
  - mention_bot 权重从 0.5 降低到 0.35
  - expect_response 权重从 0.35 降低到 0.25
  - chat_topics 权重从 0.25 降低到 0.2
  - 积极情感触发阈值从 0.3 提高到 0.5，避免群聊"哈哈哈"误触发

- **紧急度冷却乘数调整** (`iris_memory/core/constants.py`)
  - CRITICAL 乘数从 0.25 提高到 0.5（冷却时间：60s × 0.5 = 30s）
  - HIGH 乘数从 0.5 提高到 0.75（冷却时间：60s × 0.75 = 45s）
  - 避免高紧急度回复冷却时间过短导致频繁触发

- **智能增强参数调整** (`iris_memory/core/defaults.py`)
  - smart_boost_window 从 120s 缩短到 60s（不超过冷却时间）
  - smart_boost_threshold 从 0.25 提高到 0.4（与 MEDIUM 阈值一致）
  - 确保智能增强窗口不会与冷却机制冲突

### Fixed
- **每日计数惰性重置** (`iris_memory/proactive/proactive_manager.py`)
  - 新增 `_last_reset_date` 跟踪重置日期
  - 新增 `_check_daily_reset()` 方法实现跨日自动重置
  - 修复每日计数从未被重置的问题

- **用户发言时间记录时机** (`iris_memory/proactive/proactive_manager.py`)
  - 将 `_record_user_message()` 调用从 `_process_task` 移至 `handle_batch`
  - 确保智能增强窗口基于用户发言时间而非 Bot 回复时间
  - 避免 Bot 自身回复刷新窗口导致"滚雪球"效应

- **冷却时间记录时机** (`iris_memory/proactive/proactive_manager.py`)
  - 将 `last_reply_time` 记录从 `handle_batch` 移至 `_process_task` 发送成功后
  - 确保冷却时间基于实际发送时间而非入队时间

- **KV 持久化 is_async 配置错误** (`iris_memory/services/persistence_service.py`)
  - 修复同步方法被错误标记为异步导致 `await` 报错的问题
  - `serialize_whitelist`/`deserialize_whitelist` 设置 `is_async=False`
  - `member_identity.serialize`/`deserialize` 设置 `is_async=False`
  - `activity_tracker.serialize`/`deserialize` 设置 `is_async=False`
  - 错误信息：`object list can't be used in 'await' expression`

### Tests
- **连续回复限制测试** (`tests/proactive/test_consecutive_limit.py`)
  - 新增连续回复限制基本逻辑测试
  - 新增窗口过期自动清理测试
  - 新增会话隔离测试
  - 新增 handle_batch 集成测试

## [v1.9.2] - 2026-03-02

### Added
- **命令处理与权限管理** (`iris_memory/services/business_service.py`, `iris_memory/services/memory_service.py`)
  - 新增 `handle_command()` 方法处理管理命令
  - 实现管理员权限检查机制
- **检索策略实现** (`iris_memory/retrieval/`)
  - 新增多种检索策略支持
- **智能增强配置更新** (`iris_memory/proactive/`)
  - 更新 smart boost 配置，增强主动回复任务管理
- **语义提取与聚类测试** (`tests/`)
  - 新增语义提取、聚类和置信度机制的全面测试

### Changed
- **ChromaManager 架构重构** (`iris_memory/storage/chroma_manager.py`)
  - 从 Mixin 继承模式重构为组合模式
  - 提升代码可维护性和可测试性
- **MemoryService 初始化逻辑** (`iris_memory/services/memory_service.py`)
  - 实现 ServiceInitializer，将初始化逻辑内联到 MemoryService
- **KV 存储逻辑简化** (`iris_memory/storage/`)
  - 简化 KV 加载和保存逻辑，采用配置驱动方式

### Fixed
- **主动回复人格传递** (`iris_memory/proactive/proactive_event.py`, `iris_memory/proactive/proactive_manager.py`)
  - 修复主动回复使用默认人格而非配置人格的问题
  - `ProactiveMessageEvent` 新增 `persona_id` 参数并设置 `self.persona`
  - `QueuedMessage`、`ProactiveReplyTask` 等数据类添加 `persona_id` 字段
  - 整个调用链正确传递 `persona_id`
