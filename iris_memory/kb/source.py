"""知识源抽象：大脑访问外部知识的唯一通道。

定位见 `BRAIN.md` 第五节。知识不属大脑自有记忆——它是**外部参考资料**，
由宿主或第三方提供，大脑只负责「问」和「用」。

与推断层同理，这里也用契约—实现：

- `KnowledgeSource` 是协议，业务层只认识它；
- `AstrBotKnowledgeSource` 借用宿主原生知识库；
- 未来可新增自建知识库、只读文件库等实现，业务代码不动。

**为什么必须带探针**
------------------

宿主知识库有两处已知的静默失败：

1. `kb_mgr.initialize` 吞掉全部异常 —— 初始化失败时上层无感知；
2. `retrieval/manager.py:_dense_retrieve` 吞掉单库异常后继续 ——
   多库场景会**静默丢库**，只返回剩下那部分结果。

对一个以记忆为核心的系统，「安静地少一块知识」比直接报错更危险：模型会
基于残缺事实自信作答。因此 `SearchOutcome` 必须携带健康信息，调用方据此
决定是「照常注入」还是「注入并注明覆盖不全」或「跳过」。
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Protocol, runtime_checkable


@dataclass
class Evidence:
    """一条知识证据（检索命中的片段）。

    Attributes:
        content: 片段正文。
        score: 相关性分数（已由宿主融合排序，越高越相关）。
        source_name: 来源知识库名称。
        doc_name: 文档名，用于在注入时标注出处。
        doc_id: 文档标识。
        chunk_id: 片段标识。
    """

    content: str = ""
    score: float = 0.0
    source_name: str = ""
    doc_name: str = ""
    doc_id: str = ""
    chunk_id: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "content": self.content,
            "score": self.score,
            "source_name": self.source_name,
            "doc_name": self.doc_name,
            "doc_id": self.doc_id,
            "chunk_id": self.chunk_id,
        }


@dataclass
class SearchOutcome:
    """一次知识检索的完整结果，**含健康信息**。

    调用方不应只看 `evidence`：证据为空可能是「本来就没有」，
    也可能是「知识库坏了」，两者的处置完全不同。

    三个健康维度刻意分开，因为它们的确信度不同：

    - ``degraded``：**确定**丢了东西（源缺失、源损坏、检索调用本身失败）；
    - ``partial_sources``：健康但没返回结果的源。既可能是「本来就没有相关内容」，
      也可能是宿主 `_dense_retrieve` 静默丢库——**无法区分**，所以单独列，不并入 degraded；
    - ``coverage_incomplete``：以上两者之一，表示「这份知识可能不全」。
      注入时应据此加免责说明。

    Attributes:
        evidence: 命中的证据列表。
        requested: 请求的知识源数量。
        healthy: 实际可用的知识源数量。
        missing: 找不到的知识源名（配置写错或未创建）。
        broken: 存在但不可用的知识源 ``(name, error)``。
        partial_sources: 健康但无命中的知识源名（可能被静默丢弃）。
        failed: 检索调用本身是否失败（宿主异常）。
        notes: 探针记录（降级原因、覆盖缺口等），供日志与 Dashboard 展示。
    """

    evidence: List[Evidence] = field(default_factory=list)
    requested: int = 0
    healthy: int = 0
    missing: List[str] = field(default_factory=list)
    broken: List[tuple] = field(default_factory=list)
    partial_sources: List[str] = field(default_factory=list)
    failed: bool = False
    notes: List[str] = field(default_factory=list)

    @property
    def degraded(self) -> bool:
        """是否**确定**发生降级（源缺失/损坏，或检索调用失败）。"""
        return (
            self.failed
            or bool(self.missing)
            or bool(self.broken)
            or (self.requested > 0 and self.healthy < self.requested)
        )

    @property
    def coverage_incomplete(self) -> bool:
        """覆盖是否可能不完整（含无法区分的静默丢库）。"""
        return self.degraded or bool(self.partial_sources)

    @property
    def usable(self) -> bool:
        """是否有可用于注入的证据。"""
        return bool(self.evidence)

    def summary(self) -> str:
        """一行摘要，用于日志。"""
        return (
            f"requested={self.requested} healthy={self.healthy} "
            f"hits={len(self.evidence)} degraded={self.degraded} "
            f"incomplete={self.coverage_incomplete}"
            + (f" notes={'|'.join(self.notes)}" if self.notes else "")
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "requested": self.requested,
            "healthy": self.healthy,
            "hits": len(self.evidence),
            "degraded": self.degraded,
            "coverage_incomplete": self.coverage_incomplete,
            "missing": list(self.missing),
            "broken": [list(b) for b in self.broken],
            "partial_sources": list(self.partial_sources),
            "failed": self.failed,
            "notes": list(self.notes),
        }


@runtime_checkable
class KnowledgeSource(Protocol):
    """知识源协议。

    实现者只需提供「按查询检索」与「健康状态」两件事。
    """

    async def search(
        self,
        query: str,
        *,
        top_k: int = 5,
        scope: str = "",
    ) -> SearchOutcome:
        """检索知识。

        Args:
            query: 查询文本。
            top_k: 期望返回的证据条数。
            scope: 作用域（如群 ID），实现可据此过滤或选择知识库。

        Returns:
            含健康信息的检索结果。**任何情况下都不应抛异常**——
            知识不可用是常态，不该打断对话。
        """
        ...

    def stats(self) -> Dict[str, Any]:
        """返回健康统计，供 Dashboard 展示。"""
        ...


__all__ = [
    "Evidence",
    "KnowledgeSource",
    "SearchOutcome",
]
