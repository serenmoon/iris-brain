# 大脑 - 三合一智能陪伴
> 面向 AstrBot 的轻量化三合一智能陪伴插件：记忆、主动回复、人格自学习迭代。
>
> 面板与插件市场显示名为 **大脑**；插件标识符仍为 `astrbot_plugin_iris_memory`，
> 仓库仍为 `serenmoon/iris-brain`——标识符决定数据目录，改名会丢数据，因此刻意不动。

[![AstrBot Plugin](https://img.shields.io/badge/AstrBot-Plugin-6f42c1)](https://github.com/AstrBotDevs/AstrBot)
[![License](https://img.shields.io/badge/License-AGPL--3.0-blue.svg)](#许可证与版权)
[![License](https://img.shields.io/badge/License-AGPL--3.0-blue.svg)](#许可证与版权)
[![Derived](https://img.shields.io/badge/derived-leafliber%2Fastrbot__plugin__iris__memory-lightgrey)](https://github.com/leafliber/astrbot_plugin_iris_memory)

> **代码血缘来自上游，技术路线不再跟随上游。**
> 本仓库源自 [leafliber/astrbot_plugin_iris_memory](https://github.com/leafliber/astrbot_plugin_iris_memory)
> （作者 **Leafiber**），自 `1.0.0` 起**与上游脱离、独立演进**。
> 原始代码版权归原作者所有，本仓库永久保留其署名与 AGPL-3.0 许可。

## 关于本仓库

**定位：一套可独立运行的大脑——记忆 + 人格 + 推断 + 知识。**
详见 [BRAIN.md](./BRAIN.md)。

| 项目 | 说明 |
| --- | --- |
| 本仓库 | [serenmoon/iris-brain](https://github.com/serenmoon/iris-brain)，**独立演进**，非官方、非上游维护 |
| 血统来源 | [leafliber/astrbot_plugin_iris_memory](https://github.com/leafliber/astrbot_plugin_iris_memory)，作者 **Leafiber**（代码来源，已不再同步） |
| 当前版本 | **`4.01.1`**（别名方向自检 + BOM 兼容；与 `1.20` 数据完全兼容，插件标识名未变） |
| 版本规则 | 三段式 `X.YY.Z`：`X` 大版本，`YY` 功能更新，`Z` 缺陷修复；详见 [FORK.md](./FORK.md#五版本规则) |
| 版权与许可 | 原始代码版权归原作者 **Leafiber** 所有；沿用 **AGPL-3.0**，本仓库自有部分同样以 AGPL-3.0 发布 |
| 与上游的关系 | **派生但已脱离**：保留血缘与署名，停止 rebase 同步，独立定义产品方向；详见 [FORK.md](./FORK.md) |
| 架构边界 | [BRAIN.md](./BRAIN.md)：能力归属、分层约束、推断与知识层的接入方式 |

**「独立演进」指技术路线独立，不改变许可证与署名义务。** 移除或替换上游署名、改用非 AGPL 兼容许可，均不符合本仓库约定。

上游的通用实现（记忆、主动回复、人格迭代的能力与配置项）仍可作参考；但本仓库的行为与默认值以自己的文档为准，**遇到差异以本仓库为准**。

### 本仓库相对上游的改动（摘要）

| 类别 | 内容 |
| --- | --- |
| 上下文 | 统一 token 预算（`token_budget_max_tokens` 约束当前输入与 L1/L2/画像/L3/学习），相邻重复回复去重，摘要前清理未解析的图片占位符 |
| 图片 | 本轮图片描述注入、图片描述写入 L2 长期记忆（按会话隔离、精确去重、TTL）、`get_recent_images` 工具、占位符缺失时的缓存回填 |
| 平台 | Telegram 专用适配器：图片下载与解析、引用消息还原、`message_id`，替代原先的通用降级 |
| 稳定性 | 错误友好化严格判定，不再把含 API/错误字样的正常回复替换成友好提示；拦截时记录原始错误 |

完整清单、守卫断言与实现位置见 [FORK.md](./FORK.md)；本仓库向上游提交的问题见 [Issue #50–#56](https://github.com/leafliber/astrbot_plugin_iris_memory/issues)。

---

大脑用一个插件完成三件彼此关联的事：让机器人长期记住用户和群聊、在合适的时机自然参与对话，并从真实交流中安全地迭代指定 Persona。所有核心数据默认落在本地，昂贵模型调用前都有本地门控、增量判断或批处理。

## 核心能力

| 能力 | 作用 | 轻量化设计 |
| --- | --- | --- |
| 记忆 | L1 会话缓冲、L2 向量记忆、L3 知识图谱、用户/群画像 | FAISS + SQLite；分层注入预算；梦境任务增量加工 |
| 情绪 | 双驱模型（力比多/攻击性）：好感、亲近、敌意随对话演化 | 潜意识分析每轮一次轻量调用；二次曲线自动衰减回基线 |
| 主动回复 | 跟话、跟进、主动发起、被动观察 | SignalGate 本地零 LLM 门控；单次统一决策；冷却与退避 |
| 人格自学习迭代 | 从指定群和用户的真实表达中迭代具名 Persona | 脱敏采样；分析/生成/审查分离；审批、冲突保护与非破坏性回滚 |

辅助能力包括图片理解、表达模式学习、错误消息友好化、Markdown 清理、数据备份以及 AstrBot Dashboard 管理页面。

## 它像一颗大脑

本插件不只是「记忆 + 回复」的功能堆叠，而是按**脑区**分工组织起来的。理解这张图，
就能明白它为什么会「记得住、有情绪、会主动、还会睡一觉整理记忆」。

```
┌────────────────────── 身体（AstrBot 宿主）──────────────────────┐
│  QQ / Telegram / 网页接入 · 收发消息 · 账号凭证                 │
└───────────────────────────────┬────────────────────────────────┘
                    丘脑：把异构平台消息归一成统一事件
┌───────────────────────────────▼────────────────────────────────┐
│                          大 脑 本 体                            │
│                                                                │
│  枕叶 · 看见      图片解析、图像记忆                            │
│  颞叶 · 记住      长期记忆(L2) · 知识图谱(L3) · 识别「这是谁」   │
│  额叶 · 思考      推理表达 · 决策主动 · 人格演化 · 工作记忆(L1)  │
│                                                                │
│  海马体 · 定型    L1 短期 → L2 长期的转移与巩固                 │
│  杏仁体 · 感受    双驱情绪（亲近 / 敌意）· 威胁信号快速筛选      │
│  下丘脑 · 调节    情绪衰减节律 · 夜间静默 · 调用限流 · 配额      │
└───────────────────────────────▲────────────────────────────────┘
                    外部知识：检索后作为参考资料注入
┌───────────────────────────────┴────────────────────────────────┐
│        知识库（AstrBot 原生）· 文档 / FAQ / 手册                │
└────────────────────────────────────────────────────────────────┘
```

> 知识库是**外部资料**而非大脑记忆——大脑只负责「问」和「用」，
> 存储与检索引擎完全复用 AstrBot 原生能力。

### 各脑区对应的能力

| 脑区 | 在本插件里做什么 | 你能观察到的表现 |
| --- | --- | --- |
| **枕叶** | 解析图片内容并存入图像记忆 | 发过的图，之后能被「记得」并提起 |
| **颞叶** | 长期记忆、语义关联、认出聊天对象 | 换了话题、隔了几天仍能接上；认得出是「你」 |
| **额叶** | 思考与表达、决定要不要主动说话、人格演化 | 回复贴合人格；该说话时说话，不该刷屏时不刷 |
| **海马体** | 把最近的对话压缩成长期记忆 | 聊完一段时间后，细节变成「印象」留下来 |
| **杏仁体** | 情绪反应与快速判断（值不值得理会） | 被冒犯时态度会变冷；有情绪惯性，不 instantaneous 翻转 |
| **下丘脑** | 让情绪随时间平复、夜间保持安静、控制调用频率 | 生气不会一直气；深夜不打扰；不会失控刷模型 |

> **顶叶（身体意识/空间感）暂未实现**——聊天场景没有躯体输入，强行模拟只会是假象，
> 因此明确留白而非硬造。详见 [BRAIN.md](./BRAIN.md)。

### 为什么这样拆

同一个问题「机器人为什么不理我」可能有很多原因：是没被唤醒（额叶）、
是没记住上下文（颞叶）、还是情绪上还没缓过来（杏仁体）。
按脑区组织后，**每个环节都能在 Dashboard 里单独观察与调节**，而不是混在一个黑盒里。

### 外部知识（知识库）

把 AstrBot 知识库里的文档接进对话，让机器人能回答「手册里写了什么」这类问题。

与记忆的区别很关键：

| | 记忆（L2/L3） | 知识库 |
| --- | --- | --- |
| 来源 | 机器人自己聊出来的 | 你上传的文档 |
| 内容 | 「他上次说过喜欢咖啡」 | 「产品保修期是 12 个月」 |
| 变旧 | 会遗忘、会衰减 | 不会，除非你改文档 |

启用方式：在 AstrBot 里创建知识库并上传文档，然后在插件配置的「知识层」里
填写知识库名称。

> **降级是可见的**：如果某个知识库缺失、初始化失败或检索异常，注入文本里会
> 明确写出「以上内容可能不完整」。这样模型不会把「没检索到」当成「不存在」
> 而给出错误结论。相关统计可在 Dashboard 查看。

## 为什么轻量

- 使用 `faiss-cpu`、SQLite 和 AstrBot KV，不依赖 ChromaDB、torch、transformers 等大型运行时。
- L1、L2、L3 分别设置注入预算，避免把全部历史直接塞入上下文。
- 主动回复先经过本地信号门控，只有候选事件才调用统一决策模型。
- 梦境任务采用零 LLM 时间锚定、共享近邻扫描、批量矛盾判断、增量知识归纳和批量 Embedding。
- 人格学习只把经过筛选、去重和脱敏的样本交给分析模型；生成和审查阶段不接触原始群聊语料。

## 安装前须知

1. 建议使用 AstrBot `>= 4.23.6`。
2. 不要与 `astrbot_plugin_iris_chat_memory` 或 `astrbot_plugin_iris_reply` 同时启用；功能存在重叠。
3. 必须将 AstrBot 的 `provider_ltm_settings.group_message_max_cnt` 设置为 `0`，由本插件统一管理上下文。否则可能出现重复注入和第三人称复述。
4. 若希望“先发内容、再单独 @ 机器人”时由本插件结合 L1 回复，请启用 `extras.pure_at_reply.enable`，并关闭 AstrBot 的 `platform_settings.empty_mention_waiting`（“只 @ 机器人是否触发等待”）。
5. L2 默认需要一个 AstrBot Embedding Provider。使用本地 Embedding 时，需另行安装 `sentence-transformers`。
6. 从 v2 升级的用户先阅读 [从 v2 迁移](#从-v2-迁移)。

### 平台支持说明

- **aiocqhttp（QQ 个人号 / OneBot11）**：全功能支持。
- **qq_official / qq_official_webhook（QQ 官方机器人）**：支持 L1 缓冲、引用消息、图片记忆与频道 @ 提取。受 QQ 开放平台隐私设计限制：群聊/单聊不提供用户昵称与群名称（说话人以 openid 派生的稳定标签如 `成员_a3f2` 标识）；群聊中被 @ 的其他用户不透出；不支持合并转发解析；同一用户在群、单聊、频道是三个互不关联的身份，记忆与画像按场景自然隔离。主动回复受平台频控约束（被动回复有效期 5 分钟，主动消息额度约 4 条/用户/月）。
- **telegram**：上游按通用适配器降级；**本仓库已补充专用 `TelegramAdapter`**，支持图片下载与解析、引用消息还原和 `message_id`，图片记忆与 `get_recent_images` 可用（见上方[二改说明](#关于本仓库二改说明)）。
- **其他平台（webchat、wecom 等）**：经通用适配器降级，基础记忆（用户/会话识别）可用，引用、图片、@ 等平台特性不可用。

## 安装

本仓库是二改版本，**不在 AstrBot 插件市场的官方条目里**。安装方式二选一：

1. 在 AstrBot 面板的插件页添加仓库地址 `https://github.com/serenmoon/iris-brain`，安装后按面板提示重载；
2. 或将本仓库克隆到 AstrBot 的 `data/plugins/` 目录下，然后重启 AstrBot。

需要官方版本时，请改用上游 [leafliber/astrbot_plugin_iris_memory](https://github.com/leafliber/astrbot_plugin_iris_memory) 或插件市场中的官方发布。

插件会自动安装以下核心依赖：

- `faiss-cpu`
- `numpy`
- `tiktoken`
- `quart`
- `Pillow`
- `httpx`

## 快速开始

### 1. 配置记忆

在插件配置页完成以下设置：

1. 保持 `l1_buffer.enable`、`l2_memory.enable` 开启。
2. 将 `l2_memory.embedding_source` 保持为 `provider`。
3. 为 `l2_memory.embedding_provider` 选择 Embedding Provider。
4. 将 `provider_ltm_settings.group_message_max_cnt` 设置为 `0` 后重启。

使用管理员指令检查状态：

```text
/iris_mem l1 stats
/iris_mem l2 stats
```

### 2. 开启主动回复

在目标群聊中执行：

```text
/iris_reply enable
/iris_reply status
```

如需指定决策模型，可设置 `proactive.provider_id`。

### 3. 开启人格自学习迭代

1. 开启 `persona_evolution.enable`，配置分析/生成 Provider 和审查 Provider。
2. 在 AstrBot Dashboard 的「大脑」页面创建人格迭代任务。
3. 指定目标 Persona、学习群和学习用户；内置 `default` Persona 需要先克隆。
4. 审阅生成的 Revision，批准后发布；需要时可从任意已应用版本非破坏性回滚。

默认自动触发条件为累计 100 条新增有效消息且距离上次成功至少 24 小时。手动执行仍需至少 20 条有效样本。完整流程见 [人格自学习迭代](#人格自学习迭代)。

## 三合一工作流

```mermaid
flowchart LR
    A[群聊与私聊消息] --> B[本地采集与门控]
    B --> C[L1 会话缓冲]
    C --> D[L2 向量记忆]
    D --> E[L3 知识图谱]
    D --> F[用户与群画像]
    B --> G[主动回复统一决策]
    G --> H[自然跟话、跟进或发起]
    B --> I[脱敏人格学习样本]
    I --> J[分析、生成与审查]
    J --> K[Persona Revision]
    D --> L[梦境增量加工]
    E --> L
    L --> D
    L --> E
```

在线请求时，插件按预算注入 L1、L2、L3 和画像；离线任务负责总结、协调、知识归纳和清理。主动回复与人格学习复用同一消息入口，但各自拥有独立门控和存储边界。

## 记忆系统

### L1：近期上下文

三段式 FIFO 缓冲保存近期消息，并通过滚动总结进入 L2。当前用户消息会在注入时排除，避免重复上下文。

### L2：长期语义记忆

SQLite 保存内容和元数据，FAISS 保存向量索引。支持语义检索、persona 隔离、群记忆隔离以及基于时间、访问频率和置信度的遗忘评分。

### L3：知识图谱

以节点和边保存实体关系，通过关键词和 L2 来源记忆进行路径扩展。节点、边、提取与检索链路均支持 `persona_id` 隔离。

### 梦境增量加工

梦境任务由 5 个实际执行阶段组成，每个阶段有独立的新配置开关：

| 阶段 | 配置键 | 行为 |
| --- | --- | --- |
| 时间锚定 | `scheduled_tasks.dream_stage_temporal_anchor_enabled` | 用确定性规则把相对时间转为绝对日期，不调用 LLM |
| 记忆协调 | `scheduled_tasks.dream_stage_reconciliation_enabled` | 共享一次近邻扫描，完成重复合并和批量矛盾消解 |
| 知识归纳 | `scheduled_tasks.dream_stage_knowledge_induction_enabled` | 增量发现模式，并把 L2 实体关系提取到 L3 |
| L2 清理 | `scheduled_tasks.dream_stage_l2_pruning_enabled` | 按 persona 清理低价值向量记忆 |
| L3 维护 | `scheduled_tasks.dream_stage_l3_maintenance_enabled` | 每轮只执行一次全局图谱去重、孤儿清理和淘汰 |

旧版 6 个梦境子功能开关已移除且不会自动映射。升级后请按需要重新设置以上 5 个阶段开关，具体变更见 [CHANGELOG](./CHANGELOG.md)。

## 主动回复

主动回复支持四种动机：

- `chime_in`：话题相关时自然插话。
- `follow_up`：持续关注指定用户或话题。
- `initiate`：群聊长时间安静时主动发起话题。
- `watch`：只观察并更新对话锚点，不发言。

SignalGate 会先根据消息信号、冷却和静音时段进行本地判断。通过门控后，统一决策模型一次输出是否发言、内容、话题、关注对象、漂移和冷却建议。

主动发起按群独立预约：达到最小静默底线后使用概率风险率评估，滚动 24 小时限额避免零点同步；静音结束会重新随机延后。决策必须说明 `why_now` 与 `topic_source`，发送前还会再次检查期间是否出现新消息。

常用指令：

```text
/iris_reply enable
/iris_reply disable
/iris_reply status
/iris_reply reset
/iris_reply cooldown [分钟]
/iris_reply willingness [低|中|高]
/iris_reply initiate
```

## 人格自学习迭代

人格迭代采用受控 Revision 工作流：

1. 从管理员指定的群和用户采集真实表达。
2. 在本地执行拒绝规则、PII 脱敏、去重、限长和均衡抽样。
3. 分析表达特征，生成候选 Persona 变更。
4. 使用独立审查模型和确定性校验检查候选。
5. 根据配置自动发布或等待人工审批。
6. 保存完整 Run、Revision 和逐字 Diff，支持冲突处理与回滚。

默认仅维护 Persona 中的 `IRIS_EVOLUTION` 受控区块，避免覆盖管理员手写内容。任何外部编辑冲突都会停止自动发布。

管理指令：

```text
/iris_mem evolve status [job_id]
/iris_mem evolve run <job_id>
/iris_mem evolve pause <job_id>
/iris_mem evolve resume <job_id>
/iris_mem evolve rollback <job_id> <revision_id>
```

## 管理指令

`/iris_mem` 的基本格式为：

```text
/iris_mem <模块> <操作> [范围]
```

| 模块 | 常用操作 |
| --- | --- |
| `l1`、`l2`、`l3` | `stats`、`clear` |
| `profile` | `show`、`reset`、`group` |
| `learning` | 表达学习管理 |
| `evolve` | `status`、`run`、`pause`、`resume`、`rollback` |
| `all` | `clear` |

范围参数支持 `@用户`、`--group` 和 `--all`。执行 `/iris_mem help` 可查看当前版本的完整帮助。

插件还提供以下 Function Calling 工具：

- 记忆：`save_memory`、`search_memory`、`correct_memory`、`save_knowledge`、`search_knowledge_graph`、`get_profile`
- 主动回复：`add_follow_up`、`end_follow_up`、`set_cooldown`

## 配置

主要配置组如下：

| 配置组 | 用途 |
| --- | --- |
| `l1_buffer` | 近期上下文、总结和图片解析 |
| `l2_memory` | Embedding 来源、向量检索与注入 |
| `l3_kg` | 知识图谱和提取 Provider |
| `profile` | 用户/群画像和好感度 |
| `scheduled_tasks` | 梦境任务 Provider 与 5 个阶段开关 |
| `proactive` | 主动回复总开关、统计和决策 Provider |
| `persona_evolution` | 人格学习、生成、审查、采样与发布 |
| `learning` | 群聊表达模式学习 |
| `isolation_config` | 群记忆、画像与 persona 隔离 |
| `context_control` | AstrBot 上下文接管 |
| `extras` | 纯 @ 回复、错误消息友好化与 Markdown 输出清理 |

高级记忆参数保存在插件数据目录的 `hidden_config.json`，也可从 Dashboard 的“隐藏配置”页面编辑。主动回复高级参数由 Dashboard 管理并存储为 KV overrides。

默认上下文预算：L1 队列 4000 token、L2 注入 2000 token、L3 注入 600 token、单条记忆注入最多 300 字符。

## Dashboard

插件复用 AstrBot Dashboard 的鉴权与页面托管。在「大脑」页面可以管理：

- L1、L2、L3 和画像
- 主动回复开关、统计和高级参数
- 表达模式学习
- 人格迭代任务、Run、Revision、审批与回滚
- 数据导入导出、运行日志和隐藏配置
- **大脑状态**：情绪中枢、知识层健康、推断后端

### 大脑状态页

新增的「大脑状态」页把三块能力做成可观察的视图：

| 标签页 | 看什么 |
| --- | --- |
| **情绪中枢** | 自身双驱状态（力比多 / 攻击性，当前值 vs 基线）、受影响的用户数、平均好感、好感分布直方图、逐用户明细与情绪标签；可对单个用户**重置**情绪 |
| **知识层** | 知识源名单（按健康状态着色）、累计检索与降级次数、最近一次探针详情；**可现场运行探针**，不必等真实对话就知道知识库通不通 |
| **推断后端** | 当前后端类型、是否已解耦、并发与队列/熔断指标 |

> 知识层标签页会明确列出「配置了但找不到」「存在但初始化失败」「无结果而被静默丢弃」三类问题。
> 这是刻意的：知识检索的失败**默认是安静的**，不主动暴露就等于不存在。

## 数据与隐私

- L2、L3、画像和人格迭代记录默认保存在本地 SQLite / FAISS 数据目录。
- 主动回复状态和高级配置保存在 AstrBot KV。
- 只有调用所配置的 LLM 或 Embedding Provider 时，必要文本才会发送到对应服务。
- 人格学习原始样本仅进入风格分析阶段；生成和审查阶段只接收结构化结果。
- 可通过 Dashboard 或管理指令按用户、群或全局删除数据。

请根据所使用 Provider 的隐私政策和所在地区法规决定是否启用相关云端能力。

## 从 v2 迁移

首次启动 v3 时，插件会尝试一次性迁移旧 ChromaDB 记忆、知识图谱、画像、主动回复白名单和部分旧配置，并在迁移前备份到 `<数据目录>/legacy_backup/`。

旧 ChromaDB 记忆迁移需要额外安装 `chromadb`；未安装时只跳过 L2 迁移，不阻塞插件启动。详细步骤、验证和回滚方式见 [从 v2 迁移](#从-v2-迁移)。

梦境阶段开关属于本轮重构后的新配置，不参与旧 6 开关迁移。

## 常见问题

### 记忆没有注入，或者机器人用第三人称复述自己

确认 `provider_ltm_settings.group_message_max_cnt = 0`，然后重启 AstrBot。内置上下文与「大脑」同时注入会造成重复信息。

### L2 没有检索结果

确认 `l2_memory.enable=true`、Embedding Provider 可用，并使用 `/iris_mem l2 stats` 检查是否已有记忆。之后再调整 `relevance_threshold` 或 `top_k`。

### 主动回复没有发言

使用 `/iris_reply status` 检查群开关、冷却和静音时段。需要时调整 willingness，并在 Dashboard 查看决策统计。

### 主动回复过于频繁

降低 willingness，延长冷却，或在 Dashboard 调整 backoff、boost 和静音时段。

### 人格迭代任务显示 conflict

目标 Persona 在任务基线之外被人工或其他插件修改。为避免覆盖外部编辑，自动发布会停止。请在 Dashboard 审阅并采纳当前 Persona 为新基线，或人工处理冲突后恢复任务。

## 开发与测试

```bash
python -m pip install -r requirements.txt -r requirements-dev.txt
python -m pytest -q
```

提交 Pull Request 前，请确保测试通过、没有提交本地数据文件，并在涉及配置或用户行为变更时同步更新 CHANGELOG。

## 文档

- [**维护手册**](./MAINTENANCE.md) —— 改哪里、哪些不能改、怎么验证与发布（人 / AI 通用，建议先读）
- [设计说明（脑区映射与取舍理由）](./BRAIN.md)
- [Fork 维护说明（版本规则、与上游的关系）](./FORK.md)
- [更新日志](./CHANGELOG.md)
- [Web 前端开发说明](./iris_memory/web/README.md)
- [AstrBot 插件开发文档](https://docs.astrbot.app/dev/star/plugin-new.html)

> v2 → v3 的数据迁移见下文「从 v2 迁移」一节与 `iris_memory/legacy_migration/`；
> 人格自学习迭代见「人格自学习迭代」一节与 `iris_memory/persona_evolution/`。

## 贡献与反馈

- **上游通用问题**（插件本身的记忆、主动回复、人格迭代行为）：请提到上游仓库 <https://github.com/leafliber/astrbot_plugin_iris_memory/issues>，由原作者处理；
- **二改相关问题**（统一上下文预算、图片上下文与长期记忆、Telegram 适配器、错误友好化严格匹配等）：提到本仓库 Issue。

请在问题描述中附上 AstrBot 版本、插件版本（`1.00`）、关键配置和脱敏后的日志。

## 许可证与版权

本项目采用 **AGPL-3.0** 许可证。

本仓库是 [leafliber/astrbot_plugin_iris_memory](https://github.com/leafliber/astrbot_plugin_iris_memory) 的二改分支：

- **原始代码版权归原作者 Leafiber 所有**，本仓库保留其署名、版权声明与 AGPL-3.0 许可，不作任何形式的闭源或再许可；
- 本仓库新增/修改的部分（见 [FORK.md](./FORK.md) 功能清单）同样以 AGPL-3.0 发布；
- 本仓库对上游问题仅以 Issue / 建议形式反馈，不代替原作者对上游项目负责；上游的版本、发布与支持以其原仓库为准。

若你只需要官方版本，请直接使用上游仓库或 AstrBot 插件市场中的官方发布。
