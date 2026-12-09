# BRAIN.md — 定位与架构边界

本仓库的定位不是「一个记忆插件」，而是**一套可独立运行的大脑**。

本文档定义大脑的**边界**：哪些能力由本仓库自己实现，哪些委托给宿主，
以及为了让「独立」成立必须满足的约束。**与上游的关系见 [FORK.md](./FORK.md)。**

---

## 一、核心定位

> **记忆 + 人格 + 推断 + 知识 = 大脑**
>
> 宿主（AstrBot）提供**身体**：IM 平台的接入、消息收发、凭证与账号。
> 大脑负责**想**，身体负责**说**。

这个划分决定了一条硬规则：

**大脑不得依赖宿主的实现细节。** 宿主可以换，大脑不应该跟着重写。

---

## 二、能力归属

| 能力 | 归属 | 当前实现位置 | 状态 |
| --- | --- | --- | --- |
| **记忆** | 自有 | `l1_buffer/`（工作记忆）、`l2_memory/`（长期，FAISS+SQLite+FTS 混合检索）、`l3_kg/`（知识图谱）、`profile/`（画像）、`learning/`（表达风格） | 已完整 |
| **人格** | 自有 | `persona_evolution/`（自迭代）、`core/persona.py` | 已完整 |
| **推断** | **自有（目标）** | `llm/` | ⚠️ 当前借用宿主 Provider，见第四节 |
| **知识** | 委托宿主 | 未接入 | ⚠️ 使用 AstrBot 原生知识库，见第五节 |
| **离线固化** | 自有 | `dream/`（整合 / 矛盾消解 / 模式发现 / 剪枝） | 已完整 |
| **主动行为** | 自有 | `proactive/`（默认关闭，含多重限流） | 已完整 |
| **身体（IM）** | 宿主 | `platform/` 适配器 | 不属于大脑 |

### 关键事实：记忆层已经是独立的

`l1_buffer` / `l2_memory` / `l3_kg` / `profile` / `dream` / `tasks` / `utils` 这 7 个子系统
**对宿主 `astrbot` 零 import**。其中 `l3_kg`、`dream`、`l1_buffer`、`tasks`、`utils`
连 "astrbot" 这个词都不出现；`l2_memory`、`profile` 中的提及全部是注释与 docstring。

**这意味着「大脑」不是新方向，而是对现状的确认**——记忆与人格早已自足，
唯一还没自治的是**推断**，以及尚未接线的**知识**。

---

## 三、架构分层

```
┌──────────────────────────────────────────────────────────────┐
│  身体层（宿主 AstrBot）                                        │
│  platform 适配器 · 消息事件 · 账号与凭证 · WebUI 宿主          │
└───────────────────────────┬──────────────────────────────────┘
                            │ 钩子边界（唯一的接触面）
                            │ on_message / on_llm_request / on_llm_response
                            │ on_decorating_result / after_message_sent
┌───────────────────────────▼──────────────────────────────────┐
│  core/  —— 钩子翻译层                                         │
│  把宿主事件翻译成大脑可理解的输入，把大脑的结论翻译回宿主        │
├──────────────────────────────────────────────────────────────┤
│  大脑本体（不依赖宿主）                                        │
│                                                              │
│   记忆：l1_buffer → l2_memory → l3_kg / profile / learning     │
│   人格：persona_evolution                                     │
│   推断：llm/  (InferenceBackend 抽象)          ← 目标         │
│   知识：kb/   (KnowledgeSource 抽象)           ← 目标         │
│   固化：dream/                                                │
└──────────────────────────────────────────────────────────────┘
```

**约束**：箭头只能自上而下。`l2_memory` 等模块**不允许** import `core/` 或宿主类型。
如果某个记忆模块需要「当前会话」信息，由 `core/` 传入值对象，而不是传 `event`。

### 脑区映射（四大脑叶）

用解剖学脑区给各子系统定位，作为**职责归属的判据**：新增能力先问「它属于哪个脑叶」，
再决定放进哪个目录，避免功能堆进 `core/` 变成杂物间。

| 脑叶 | 生理职责 | 本仓库对应实现 | 状态 |
| --- | --- | --- | --- |
| **额叶** | 思考、计划、决策、注意力、**动机**、人格、工作记忆、语言表达 | `llm/`（思考与表达）、`proactive/`（决策与主动性）、`persona_evolution/`（人格）、`l1_buffer/`（工作记忆） | 已具备 |
| **顶叶** | 触觉、温度、痛压觉、空间认知、**身体意识** | **无对应实现** | **空白** |
| **颞叶** | 听觉、语言理解、人脸识别、**情绪反应**、**长期记忆** | `l2_memory/`（长期记忆）、`l3_kg/`（语义关联）、`profile/`（识别「这是谁」）、`learning/`（语言理解与风格）、`dream/`（离线固化） | 已具备（情绪见下） |
| **枕叶** | 视觉、图像识别 | `image/`（图片解析与图像记忆） | 已具备 |

**关键结论**：四叶中**只有顶叶（身体意识/空间感）是真正的空白**。其余三叶都已落地。

#### 情绪反应：颞叶的缺口，以及它与「动机」的错位

情绪反应属颞叶，但驱动情绪的力比多/攻击性双驱本质上是**动机系统**（额叶）。
现有第三方插件 `astrbot_plugin_affection`（`middcom/astrbot_plugin_affection`）正是这套模型：

| 该插件的部件 | 归属脑叶 |
| --- | --- |
| 好感度 + 双驱（libido/aggression，对他/对己） | **额叶**（动机） |
| 双驱经双线性插值映射出的情绪标签（如「亲昵」「敌意」「冷淡」） | **颞叶**（情绪反应） |
| 二次函数衰减回基线、空闲触发潜意识分析 | 额叶（动机恢复）+ 边缘系统（记忆固化，对应 `dream/`） |

**因此「情绪」横跨额叶与颞叶，不能简单塞进一个目录。**

#### 与 `astrbot_plugin_affection` 的集成现状（已核实）

两者**互不感知**：`iris_memory` 全仓对 `affection` 的引用数为 0。

| 维度 | iris_memory | affection |
| --- | --- | --- |
| 注入目标 | `req.extra_user_content_parts` | `req.messages` 末条 user 的 `content` |
| 是否冲突 | **不冲突**（不同字段，叠加生效） | — |
| 情绪表达 | `profile.emotional_baseline`（稳定/敏感/乐观/低落/焦虑，粗粒度） | 双驱插值出的细粒度情绪标签 |
| 数据存放 | `plugin_data/astrbot_plugin_iris_memory/` | 自己的 `base_data_path/{bot_id}/`（JSON） |

**风险**：模型会同时收到两套情绪信号——iris 说「此人情感基线稳定」，affection 说「当前对他敌意偏高」。
两者不矛盾但**未协调**，且 affection 的 `emotion_lock_turns`（默认 5 轮）会让信号在轮次间滞回。

**融合方向（待实施）**：见 [第八节](#八情绪中枢融合计划)。

---

## 四、推断层（待自治）

### 现状

`llm/manager.py` 有 3 处对宿主的直接依赖：

| 依赖 | 用途 |
| --- | --- |
| `context.llm_generate(...)` | 走宿主钩子链的生成 |
| `context.get_provider_by_id(id)` | 取指定 Provider 实例 |
| `context.get_using_provider()` | 取默认 Provider 实例 |

并 `from astrbot.core.provider.provider import Provider` 直接 import 宿主内部模块
（`astrbot.core.*`，**非** `astrbot.api.*` 稳定面）。

### 风险

`astrbot.core.provider.provider` 属于宿主**内部实现**，不是承诺稳定的插件 API。
宿主升级时该路径的类与方法签名可以随时变化，届时
`dream` / `persona_evolution` / `proactive` 的**全部推理会一起失效**。

### 目标

```
iris_memory/llm/
├── backend.py          # InferenceBackend 协议：
│                       #   async generate(messages, **opts) -> InferenceResult
│                       #   async generate_with_images(...)
├── backends/
│   ├── astrbot.py      # 包装宿主 Provider —— 当前唯一实现
│   └── (future)        # 直连 OpenAI / Anthropic / 本地模型
└── manager.py          # 只依赖 backend 协议，不认识宿主
```

**验收标准**：`manager.py` 中不再出现 `context.` 与 `astrbot` import；
AstrBot 支持降级为 `backends/astrbot.py` 一个文件。

---

## 五、知识层（接入宿主原生能力）

### 决定

**不重复造知识库**。AstrBot 原生知识库已具备完整能力，直接复用。

### 宿主提供了什么

`Context` 以**公有属性** `kb_manager` 暴露知识库管理器
（`astrbot/core/star/context.py:182`），能力包括：

| 方法 | 用途 |
| --- | --- |
| `create_kb` / `list_kbs` / `get_kb` / `get_kb_by_name` | 知识库生命周期 |
| `update_kb` / `delete_kb` | 维护 |
| **`retrieve(query, kb_names, top_k_fusion=20, top_m_final=5, locale=None)`** | **检索（核心）** |
| `upload_from_url` | 文档导入 |

底层检索链：dense(FAISS) + sparse(BM25) → RRF 融合 → rerank。

### 当前状态

**本仓库对原生知识库的使用为 0 处。** 这是一个尚未接线的现成能力。

### 目标

```
iris_memory/kb/
├── source.py           # KnowledgeSource 协议：
│                       #   async search(query, scope, top_k) -> list[Evidence]
└── astrbot_kb.py       # 调 context.kb_manager.retrieve，并加失败探针
```

### 必须处理的两个宿主缺陷

接入时必须在大脑侧自行兜底，**不能只信宿主返回值**：

1. **`kb_mgr.initialize` 吞掉全部异常**（`kb_mgr.py:39-59`）
   → 初始化失败时上层无感知，KB 静默不可用。
2. **`_dense_retrieve` 吞掉单库异常**（`retrieval/manager.py:481-486`）
   → 多库场景**静默丢库**，只返回剩余结果。

**探针要求**：记录 `retrieve` 是否返回 `None`、结果是否为空、请求库数与实际命中库数是否一致。
对一个以记忆为核心的系统，「安静地少一块知识」是最坏的一类失败——必须让它可见。

---

## 六、边界规则（开发时必须遵守）

1. **记忆层不 import 宿主**。新增记忆模块若需要会话信息，收值对象不收 `event`。
2. **推断通过 `InferenceBackend`**。禁止在业务模块里直接调 `context.*provider*`。
3. **知识通过 `KnowledgeSource`**。禁止在业务模块里直接调 `context.kb_manager`。
4. **钩子层是唯一翻译点**。宿主类型只允许出现在 `core/` 与 `platform/`。
5. **自有功能必须有守卫**。新增能力要同步更新 `tests/fork/test_fork_features.py`，
   否则它可能被后续改动静默删除。

---

## 七、当前与目标的差距

| 能力 | 现状 | 差距 |
| --- | --- | --- |
| 记忆 | 已完整，零宿主依赖 | — |
| 人格 | 已完整，发布流程有哈希校验与原子事务 | `update_persona` 仍是 getattr 探测 |
| 推断 | 借用宿主 Provider | **需抽 `InferenceBackend`** |
| 知识 | 未接入 | **需建 `KnowledgeSource` + 失败探针** |
| 会话表征 | 靠 `unified_msg_origin` 字符串 | 需提成 `SessionRef` 值对象 |
| 出口 | 只能经宿主回复 | 若要多身体，需 `OutputSink`（**暂不做**） |
| **情绪** | 仅画像里的粗粒度 `emotional_baseline` | **需情绪中枢**（见第八节） |
| **顶叶（身体意识）** | 无 | 空白，暂不做 |

---

## 八、情绪中枢（已实施）

> **状态**：`1.1.0` 已实施，代码在 `iris_memory/emotion/`。本节保留设计推导与取舍理由，
> 便于后续维护者理解「为什么这样分层」；实施细节见 `CHANGELOG.md`。

情绪是「大脑」缺的最后一块拼图。现有实现散落在两处，都不完整：

- `profile.emotional_baseline`：粗粒度标签（稳定/敏感/乐观/低落/焦虑），是**长期倾向**不是**当下状态**；
- `astrbot_plugin_affection`：细粒度双驱模型，但**是另一个插件**，与大脑互不感知。

### 目标形态

情绪中枢应有**两个时间尺度**，对应脑区的两个部分：

```
                     ┌─ 基线（长期）：我在他面前通常是什么状态
  情绪中枢 emotion/  │     来源：profile 分析 + 长期互动累积
                     └─ 当前（短时）：此刻我被这条消息推到了哪
                           来源：双驱值 + 衰减 + 空闲发酵
```

- **基线** 属额叶（人格/动机倾向），慢变，进入 `profile`；
- **当前** 属颞叶（情绪反应），快变，每轮参与注入；
- **衰减** 由 `tasks/` 调度（每 60s 一次），与 `dream/` 的离线固化同属后台节律。

### 两条路线（择一）

| | 路线 A：桥接（渐进） | 路线 B：吸收（彻底） |
| --- | --- | --- |
| 做法 | iris 通过 `context.get_registered_star("astrbot_plugin_affection")` 读其存储，把情绪纳入 `profile` 与注入 | 把双驱模型移植进 `iris_memory/emotion/`，**停用** affection |
| 优点 | 改动小；affection 的 KV-cache 友好注入保留；上游更新仍可受益 | 大脑自持情绪，**单一信号源**；可与人格/记忆深度联动；符合「大脑」定位 |
| 缺点 | 依赖第三方插件内部结构（`_storages` 等私有成员），脆弱；**双重情绪注入仍在** | 代码量增加（约 37 KB：情绪表 13K + 存储 6K + 衰减 8K + 潜意识 10K）；需自维护 |
| 风险 | affection 改内部实现即失效 | 移植期需严格对齐数据语义，避免情绪漂移 |

**倾向路线 B**：理由与「推断层自治」一致——大脑的核心能力不该寄居在另一个插件里。
但**先做路线 A 作为过渡**是合理的：它能在不破坏现有行为的前提下，验证「情绪进入记忆后是否改善对话」，
再决定是否投入移植。

### 实施顺序（无论选哪条）

| 阶段 | 内容 | 验收标准 |
| --- | --- | --- |
| 1 | 把脑区映射写入文档（本轮已完成） | `BRAIN.md` 有三叶对应表与缺口说明 |
| 2 | 情绪值纳入 `profile`，参与注入 | L2/画像里能查到情绪状态；注入文本含当下情绪 |
| 3 | 消解双重注入 | 模型只收到**一套**协调后的情绪信号 |
| 4 | （若选 B）移植并停用 affection | 移除 affection 后情绪行为不变 |
| 5 | 补守卫测试 | `tests/fork` 断言情绪链路存在 |

### 不做什么

- **不引入「顶叶」**（身体意识/空间感）——当前没有躯体输入，硬造只会是假抽象；
- **不改插件标识名**——情绪中枢在 `iris_memory` 内部，不新建插件，避免数据目录分裂。
