"""借用 AstrBot 原生知识库的知识源实现。

**本文件是本仓库接触 `context.kb_manager` 的唯一位置。**

## 探针设计

宿主知识库有两处静默失败，这里逐个兜住：

| 宿主缺陷 | 位置 | 本实现的探针 |
| --- | --- | --- |
| 初始化异常被吞，KB 静默不可用 | `kb_mgr.initialize` 吞全部异常 | 先逐个 `get_kb_by_name` 检查 `init_error`，把坏库记入 `broken` |
| 单库稠密检索异常被吞后继续，静默丢库 | `retrieval/manager.py:_dense_retrieve` | 比较「健康库数」与「结果中出现的 kb_id 数」，缺口记入 `notes` |
| 全部库不可用时抛 `ValueError` | `kb_mgr.retrieve` | 捕获后转成 `degraded` 的空结果，不让异常冒泡 |
| 无命中时返回 `None`；无可用 kb_id 时返回 `{}` | `kb_mgr.retrieve` | 分别识别，`None` 记「无命中」，`{}` 记「无可用库」 |

核心原则：**知识不可用是常态，绝不打断对话**；但必须让「少了一块」可见。
"""

from typing import Any, Dict, List, Optional

from ..core import get_logger
from .source import Evidence, SearchOutcome

logger = get_logger("kb.astrbot")


class AstrBotKnowledgeSource:
    """用宿主 `context.kb_manager` 实现知识源。

    Args:
        context: AstrBot Context 对象，需带 ``kb_manager`` 属性。
        source_names: 要检索的知识库名称列表。
        top_k_default: 默认证据条数。
        top_k_fusion: 融合阶段的候选数（宿主参数）。
    """

    def __init__(
        self,
        context: Any,
        source_names: Optional[List[str]] = None,
        top_k_default: int = 5,
        top_k_fusion: int = 20,
    ):
        self._context = context
        self._source_names = [str(n).strip() for n in (source_names or []) if str(n).strip()]
        self._top_k = max(1, int(top_k_default))
        self._top_k_fusion = max(1, int(top_k_fusion))
        # 最近一次健康快照，供 Dashboard 读取（不持久化，重启即重置）
        self._last_health: Dict[str, Any] = {}

    # ------------------------------------------------------------------
    # 检索
    # ------------------------------------------------------------------

    async def search(
        self,
        query: str,
        *,
        top_k: int = 5,
        scope: str = "",
    ) -> SearchOutcome:
        """检索宿主知识库并附带健康信息。

        任何异常都在内部消化并转成 `SearchOutcome.notes`，**不向外抛**。

        Args:
            query: 查询文本。
            top_k: 期望证据条数。
            scope: 未使用（宿主 KB 不按群隔离），保留以符合协议。

        Returns:
            含健康信息的检索结果。
        """
        requested = list(self._source_names)
        outcome = SearchOutcome(requested=len(requested))

        if not requested:
            outcome.notes.append("未配置知识源")
            self._last_health = outcome.to_dict()
            return outcome

        kb_manager = getattr(self._context, "kb_manager", None)
        if kb_manager is None:
            outcome.notes.append("宿主 kb_manager 不存在")
            self._last_health = outcome.to_dict()
            return outcome

        query = (query or "").strip()
        if not query:
            outcome.notes.append("空查询")
            self._last_health = outcome.to_dict()
            return outcome

        # ---- 探针 1：先自己解析名字，精确区分「找不到」与「存在但坏了」 ----
        healthy_names: List[str] = []
        for name in requested:
            try:
                helper = await kb_manager.get_kb_by_name(name)
            except Exception as exc:
                outcome.broken.append((name, f"解析失败：{exc}"))
                continue

            if helper is None:
                outcome.missing.append(name)
                continue

            init_error = getattr(helper, "init_error", None)
            if init_error:
                outcome.broken.append((name, str(init_error)))
                continue

            healthy_names.append(name)

        outcome.healthy = len(healthy_names)

        if not healthy_names:
            outcome.notes.append("全部知识源不可用")
            self._last_health = outcome.to_dict()
            logger.warning(
                f"知识检索跳过：全部知识源不可用 "
                f"(missing={outcome.missing}, broken={outcome.broken})"
            )
            return outcome

        # ---- 探针 2：调用 retrieve，逐个识别三种返回形态与异常 ----
        limit = max(1, min(int(top_k or self._top_k), self._top_k * 4))
        try:
            raw = await kb_manager.retrieve(
                query=query,
                kb_names=healthy_names,
                top_k_fusion=self._top_k_fusion,
                top_m_final=limit,
            )
        except ValueError as exc:
            # 宿主在「全部请求库不可用」时抛这个；我们已先筛过健康库，
            # 走到这里说明筛选与实际状态不一致（可能刚被删除）。
            outcome.notes.append(f"检索时全部库失效：{exc}")
            outcome.healthy = 0
            outcome.failed = True
            self._last_health = outcome.to_dict()
            logger.warning(f"知识检索降级：{exc}")
            return outcome
        except Exception as exc:
            outcome.notes.append(f"检索异常：{type(exc).__name__}: {exc}")
            outcome.failed = True
            self._last_health = outcome.to_dict()
            logger.warning(f"知识检索失败（已降级）：{exc}", exc_info=True)
            return outcome

        if raw is None:
            outcome.notes.append("无命中")
            self._last_health = outcome.to_dict()
            return outcome

        if not isinstance(raw, dict):
            outcome.notes.append(f"未知返回类型：{type(raw).__name__}")
            self._last_health = outcome.to_dict()
            return outcome

        if not raw:
            outcome.notes.append("无可用知识库（空返回）")
            outcome.healthy = 0
            self._last_health = outcome.to_dict()
            return outcome

        results = raw.get("results") or []
        outcome.evidence = [self._to_evidence(item) for item in results]
        outcome.evidence = [e for e in outcome.evidence if e.content]

        # ---- 探针 3：覆盖面检查——结果里出现的库数是否少于健康库数 ----
        # 注意：无法区分「该库本来就没有相关内容」与「宿主静默丢库」，
        # 因此只记入 partial_sources 并触发免责说明，不冒充已知降级。
        hit_sources = {e.source_name for e in outcome.evidence if e.source_name}
        if healthy_names:
            outcome.partial_sources = [n for n in healthy_names if n not in hit_sources]
            if outcome.partial_sources:
                outcome.notes.append(
                    f"部分知识源无命中：{', '.join(outcome.partial_sources)}"
                )

        if not outcome.evidence:
            outcome.notes.append("结果为空")

        if outcome.coverage_incomplete:
            logger.warning(f"知识覆盖不完整：{outcome.summary()}")

        self._last_health = outcome.to_dict()
        return outcome

    # ------------------------------------------------------------------
    # 健康与配置
    # ------------------------------------------------------------------

    def stats(self) -> Dict[str, Any]:
        """返回最近一次检索的健康快照。"""
        return {
            "source_names": list(self._source_names),
            "top_k": self._top_k,
            "last": dict(self._last_health) if self._last_health else None,
        }

    def set_source_names(self, names: List[str]) -> None:
        """更新知识源列表（供配置热更新）。"""
        self._source_names = [str(n).strip() for n in names if str(n).strip()]

    @property
    def source_names(self) -> List[str]:
        return list(self._source_names)

    # ------------------------------------------------------------------
    # 内部
    # ------------------------------------------------------------------

    @staticmethod
    def _to_evidence(item: Any) -> Evidence:
        """把宿主的 result 字典转成 Evidence，字段缺失时安全降级。"""
        if not isinstance(item, dict):
            return Evidence()
        try:
            score = float(item.get("score") or 0.0)
        except (TypeError, ValueError):
            score = 0.0
        return Evidence(
            content=str(item.get("content") or ""),
            score=score,
            source_name=str(item.get("kb_name") or ""),
            doc_name=str(item.get("doc_name") or ""),
            doc_id=str(item.get("doc_id") or ""),
            chunk_id=str(item.get("chunk_id") or ""),
        )


__all__ = ["AstrBotKnowledgeSource"]
