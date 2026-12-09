"""知识组件：把知识源接入大脑的组件体系。

职责：
1. 从配置读取启用的知识库名单；
2. 持有 `KnowledgeSource` 实现（默认借用宿主原生 KB）；
3. 提供检索与格式化，供 `core/llm_request_hook` 注入；
4. 暴露健康快照供 Dashboard 观察。

**不做什么**：不自建向量库、不做 embedding、不缓存结果。
知识是外部资料，大脑只负责「问」与「用」，复用宿主已有的完整能力。
"""

import time
from typing import Any, Dict, List, Optional

from ..core import Component, get_logger
from .source import SearchOutcome

logger = get_logger("kb.component")


class KnowledgeComponent(Component):
    """知识层组件。

    Args:
        context: AstrBot Context。
    """

    def __init__(self, context: Any = None):
        super().__init__()
        self._context = context
        self._source = None
        self._config = None
        self._last_search_at: float = 0.0
        self._search_count: int = 0
        self._degraded_count: int = 0

    @property
    def name(self) -> str:
        return "knowledge"

    # ------------------------------------------------------------------
    # 生命周期
    # ------------------------------------------------------------------

    async def initialize(self) -> None:
        """初始化知识源。"""
        try:
            from ..config import get_config

            config = get_config()
            self._config = config

            if not config.get("kb.enable"):
                self._init_error = "知识层未启用（kb.enable=false）"
                self._is_available = False
                return

            names = self._read_source_names(config)
            if not names:
                self._init_error = "知识层已启用但未配置知识库名单（kb.sources 为空）"
                self._is_available = False
                logger.warning(self._init_error)
                return

            if self._context is None or getattr(self._context, "kb_manager", None) is None:
                self._init_error = "宿主不提供 kb_manager，知识层不可用"
                self._is_available = False
                logger.warning(self._init_error)
                return

            from .astrbot_kb import AstrBotKnowledgeSource

            self._source = AstrBotKnowledgeSource(
                context=self._context,
                source_names=names,
                top_k_default=int(config.get("kb.top_k", 5) or 5),
                top_k_fusion=int(config.get("kb.top_k_fusion", 20) or 20),
            )
            self._is_available = True
            logger.info(f"知识层初始化成功，知识源：{', '.join(names)}")

        except Exception as exc:
            self._init_error = f"知识层初始化失败：{exc}"
            self._is_available = False
            logger.error(self._init_error, exc_info=True)

    async def shutdown(self) -> None:
        """释放引用。"""
        self._source = None
        self._is_available = False

    # ------------------------------------------------------------------
    # 检索
    # ------------------------------------------------------------------

    async def search(self, query: str, *, top_k: Optional[int] = None) -> SearchOutcome:
        """检索知识，失败时返回空结果而非抛错。

        Args:
            query: 查询文本。
            top_k: 证据条数，留空用配置值。

        Returns:
            含健康信息的结果。
        """
        if not self._is_available or self._source is None:
            return SearchOutcome(notes=["知识层不可用"])

        self._search_count += 1
        self._last_search_at = time.time()

        outcome = await self._source.search(
            query,
            top_k=top_k or int(self._config.get("kb.top_k", 5) or 5),
        )

        if outcome.degraded:
            self._degraded_count += 1
        return outcome

    def format_for_injection(self, outcome: SearchOutcome) -> str:
        """把检索结果格式化成可注入文本。

        降级时**必须**把覆盖缺口写进文本：让模型知道「这块知识可能不全」，
        比让它基于残缺事实自信作答更安全。

        Args:
            outcome: 检索结果。

        Returns:
            注入文本；无证据时返回空串。
        """
        if not outcome.usable:
            return ""

        lines: List[str] = []
        for idx, item in enumerate(outcome.evidence, 1):
            origin = item.doc_name or item.source_name or "知识库"
            body = item.content.strip().replace("\n\n", "\n")
            lines.append(f"{idx}. （{origin}）{body}")

        text = "【外部知识】\n" + "\n".join(lines)

        # 覆盖不完整时显式声明，避免模型把「没检索到」当成「不存在」
        if outcome.coverage_incomplete and bool(
            self._config.get("kb.note_degraded", True)
        ):
            reasons = []
            if outcome.missing:
                reasons.append(f"缺失：{', '.join(outcome.missing)}")
            if outcome.broken:
                reasons.append(
                    "不可用：" + ", ".join(f"{n}({e})" for n, e in outcome.broken)
                )
            if outcome.failed:
                reasons.append("检索失败")
            if outcome.partial_sources:
                reasons.append(f"无结果：{', '.join(outcome.partial_sources)}")
            detail = "；".join(reasons) if reasons else "部分知识源无结果"
            text += f"\n（注意：{detail}，以上内容可能不完整。）"

        return text

    # ------------------------------------------------------------------
    # 观察
    # ------------------------------------------------------------------

    def stats(self) -> Dict[str, Any]:
        """健康统计，供 Dashboard 展示。"""
        if not self._is_available or self._source is None:
            return {
                "available": False,
                "reason": self._init_error or "",
            }
        return {
            "available": True,
            "search_count": self._search_count,
            "degraded_count": self._degraded_count,
            "last_search_at": self._last_search_at,
            **self._source.stats(),
        }

    def refresh_sources(self) -> None:
        """按当前配置刷新知识源名单（供配置热更新）。"""
        if self._config is None or self._source is None:
            return
        names = self._read_source_names(self._config)
        self._source.set_source_names(names)
        logger.info(f"知识源已刷新：{', '.join(names) or '(空)'}")

    @staticmethod
    def _read_source_names(config) -> List[str]:
        """从配置读取知识库名单。

        支持 ``kb.sources`` 为列表或逗号分隔字符串，两种写法都容错。
        """
        raw = config.get("kb.sources", [])
        if isinstance(raw, str):
            items = [part.strip() for part in raw.split(",")]
        elif isinstance(raw, (list, tuple)):
            items = [str(part).strip() for part in raw]
        else:
            items = []
        return [item for item in items if item]


__all__ = ["KnowledgeComponent"]
