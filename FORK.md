# 与上游项目的关系

本仓库（`serenmoon/iris-brain`）源自 [Iris Memory](https://github.com/leafliber/astrbot_plugin_iris_memory)
（作者 **Leafiber**），但**已与上游脱离，独立演进**。

本文件是两者关系的**唯一权威说明**。它替代了此前的「Fork 维护说明」——那份文档描述的是
「跟随上游、随时 rebase 同步」的补丁栈模式，**该模式已废弃**。

## 一、当前关系（一句话）

> 代码血缘来自上游，技术路线不再跟随上游。

| 维度 | 状态 |
| --- | --- |
| 代码血缘 | **保留**。Git 历史中仍包含上游提交作为祖先，`legacy` 远程指向原派生仓库 |
| 演进方向 | **独立**。不再 rebase，不再以上游实现为基线对齐 |
| 上游同步 | **已停止**。上游后续变更不会自动进入本仓库 |
| 上游署名 | **永久保留**。原作者 **Leafiber** 的著作权、AGPL-3.0 许可与来源声明不得移除 |
| 问题反馈 | 本仓库自身的缺陷提本仓库；上游插件本身的通用问题仍属上游职责 |

## 二、为什么脱离

脱离不是因为上游不好，而是因为**定位变了**。

上游的产品定位是「AstrBot 的一个记忆插件」。本仓库的定位是
**「一套可独立运行的大脑：记忆 + 人格 + 推断」**（详见 [BRAIN.md](./BRAIN.md)）。

这个定位要求几件上游路线不会做的事：

1. **推断层自治**——不能依赖宿主 `astrbot.core.provider` 的内部接口；
2. **会话表征抽象**——不能把 IM 平台的 `event` 概念散落到记忆与人格逻辑里；
3. **知识层可替换**——原生知识库只是其中一种实现，不是唯一出口。

在这三条之上持续 rebase，每次上游改动都会与本仓库的改动结构性冲突。
`FORK.md`（旧版）第 92-97 行描述的「冲突只在自有提交里」的前提，
恰恰建立在「不与上游争同一块代码」之上——而上述三条必然要动同一块代码。

**因此：从 `1.20` 起停止跟随上游，转入独立演进。**

## 三、仓库结构

| 远程 | 地址 | 用途 |
| --- | --- | --- |
| `origin` | `serenmoon/iris-brain` | **当前主仓库**，所有开发以此为准 |
| `legacy` | `serenmoon/astrbot_plugin_iris_memory` | 脱离前的派生仓库，**只读存档，不再接收提交** |

| 分支 | 含义 |
| --- | --- |
| `master` | 当前唯一发布分支 |
| `my-fixes` | 历史别名分支，仅为兼容旧配置保留，内容与 `master` 同步 |
| `backup/merge-history` | 脱离前的历史备份，**不要**在其上继续开发 |

### 首次克隆初始化

```bash
git config http.sslBackend openssl          # Windows 上 schannel 不可用时必需
git config core.hooksPath .githooks         # 启用推送前守卫
git remote add legacy https://github.com/serenmoon/astrbot_plugin_iris_memory.git
git remote set-url --push legacy DISABLED   # 防止误推到存档仓库
```

## 四、与上游的差异化范围

自有功能不在此重复罗列，见 **[BRAIN.md](./BRAIN.md)** 的能力矩阵，以及
`tests/fork/test_fork_features.py` 中的守卫断言——**守卫测试是「哪些能力必须存在」的可执行清单**，
比文档更权威。

## 五、版本规则

本仓库使用**自己的版本号**，与上游版本号**完全解耦**；唯一来源是 `metadata.yaml` 的 `version` 字段：

| 变更类型 | 版本变化 | 示例 |
| --- | --- | --- |
| 功能更新（新增能力、行为增强） | 次版本 `+0.1` | `1.0.0 → 1.1.0 → 1.2.0` |
| 缺陷修复（不改变用法） | 修订 `+0.0.1` | `1.0.0 → 1.0.1 → 1.0.2` |
| 大版本（重构、不兼容变更） | 主版本 +1 | `1.0.0 → 2.0.0` |

约定：

- 每次发布**只升一次**版本号，并在 `CHANGELOG.md` 写 `## [<version>] - YYYY-MM-DD`；
- 版本号只写在 `metadata.yaml`，README、CHANGELOG 引用同一数字；
- **不再出现上游版本号当作插件版本**。

### 版本节点

| 版本 | 含义 |
| --- | --- |
| `1.20` | 脱离上游的最后一个跟随版本（原 `serenmoon/astrbot_plugin_iris_memory` 仓库的终态） |
| `1.0.0` | **本仓库首个正式发布版**。仅文档、元信息与仓库归属变更，**无运行时改动**；与 `1.20` 数据完全兼容 |
| `1.1.0` | **情绪中枢**：双驱情绪模型（力比多/攻击性）收归本仓库，新增 `iris_memory/emotion/`；与第三方 `astrbot_plugin_affection` 功能重叠，需停用其一 |
| `1.2.0` | **推断层自治**：新增 `InferenceBackend` 协议与 `backends/astrbot.py`，`llm/manager.py` 不再依赖宿主 Provider 内部接口 |
| `1.3.0` | **知识层**：新增 `iris_memory/kb/`，接入宿主原生知识库并带三探针（缺失 / 损坏 / 静默丢库） |
| `1.4.0` | **大脑状态面板**：Dashboard 新增「大脑状态」页，可视化情绪中枢、知识层健康与推断后端 |
| `1.5.0` | **会话身份统一**：新增 `SessionRef` 值对象与 `event_umo()`，会话键格式收敛到单一权威 |
| `1.5.1` | **品牌更名**：展示名改为「大脑」，图标改为大脑图标；插件标识符与数据目录不变 |
| `1.5.2` | **维护手册**：新增 `MAINTENANCE.md` 与免 pytest 的 `scripts/run_guard.py`；修复 README 失效链接 |

> **⚠️ 老用户必须卸载重装，不能依赖「检查更新」**
>
> 按 Semver 语义 `1.x.0 < 1.20`（`x < 20` 时恒成立），当前 `1.5.2` 仍小于 `1.20`。
> AstrBot 的更新判定逻辑是 `compare_version(local, online) < 0` 才提示更新
> （`astrbot/core/zip_updater.py:221`、`astrbot/cli/utils/plugin.py:191-198`），
> 因此**已安装 `1.20` 的环境升级到 `1.5.2` 后，面板会认为「已是最新」，不再提示后续更新**。
>
> 迁移方式（仅一次）：
> 1. 面板 → 插件 → 大脑 → 卸载（**数据目录 `data/plugin_data/astrbot_plugin_iris_memory/` 不要删**）；
> 2. 重新添加仓库 `https://github.com/serenmoon/iris-brain` 安装；
> 3. 确认版本显示为当前最新版，并检查记忆/画像/知识图谱数据仍在。
>
> 迁移后版本号只增不减；待版本号跨过 `1.20`（如 `1.30`）之后即恢复正常的更新提示。
> **已装 `1.0.0` 或更高版本的用户不受影响**——`1.2.0 > 1.1.0 > 1.0.0`，面板会正常提示更新。

## 六、升级与发布

1. 推送 `master` 到 `origin`；
2. 打开 AstrBot 面板 → 插件 → 大脑 → 更多 → 重新安装；
3. 提示「未检测到新版本」时选择「强制更新」，它会从 `origin` 重新克隆并重载；
4. 更新日志应出现新的 `[Unreleased]` 内容；确认插件重载、调度任务注册正常。

> 面板中配置的插件仓库地址必须指向 `serenmoon/iris-brain`。
> 指向 `legacy` 会拉到脱离前的旧版本。

## 七、自动守卫

- `tests/fork/test_fork_features.py`：纯文件级断言，不需要 AstrBot 运行环境；
- `.github/workflows/fork-guard.yml`：每次 push / PR 自动运行上述守卫；
- `.githooks/pre-push`：本地推送前再跑一次守卫。

```bash
git config core.hooksPath .githooks
```

## 八、许可

上游原始代码版权归原作者 **Leafiber** 所有。本仓库沿用 **AGPL-3.0**。

「独立演进」指**技术路线独立**，**不改变**代码的许可证与署名义务。
移除或替换上游署名、改用非 AGPL 兼容许可，均不符合本文件约定。
