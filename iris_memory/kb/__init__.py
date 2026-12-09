"""知识层：借用宿主原生知识库，并自带失败探针。

定位见 `BRAIN.md` 第五节。知识不属大脑自有记忆，是**外部参考资料**。

```
kb/
├── source.py       KnowledgeSource 协议 + Evidence + SearchOutcome（零宿主依赖）
├── astrbot_kb.py   AstrBotKnowledgeSource —— 唯一接触 context.kb_manager 的地方
└── component.py    KnowledgeComponent —— 配置、检索、格式化、健康统计
```

**为什么不自建知识库**：AstrBot 原生 KB 已有完整链路
（FAISS dense + BM25 sparse → RRF 融合 → rerank）。重复实现只会增加维护面，
且必然比宿主做得差。

**为什么必须带探针**：宿主有两处静默失败——`kb_mgr.initialize` 吞掉全部异常，
`_dense_retrieve` 吞掉单库异常后继续。对一个以记忆为核心的系统，
「安静地少一块知识」比直接报错更危险，因此 `SearchOutcome` 携带健康信息，
注入时会把覆盖缺口写进文本。
"""

from .component import KnowledgeComponent
from .source import Evidence, KnowledgeSource, SearchOutcome

__all__ = [
    "Evidence",
    "KnowledgeComponent",
    "KnowledgeSource",
    "SearchOutcome",
]
