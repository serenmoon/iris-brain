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
