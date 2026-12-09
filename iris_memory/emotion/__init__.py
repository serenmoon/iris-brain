"""情绪中枢：双驱情绪模型（力比多 / 攻击性）。

定位见 `BRAIN.md` 第八节。情绪横跨两个脑区：

- **基线（base）** 属额叶（人格/动机倾向），慢变，受初印象规则约束；
- **当前（current）** 属颞叶（情绪反应），快变，按二次曲线衰减回基线。

对外入口是 `EmotionComponent`；纯计算在 `tables` / `decay`，持久化在 `storage`，
LLM 翻译在 `adjuster`。这样拆分的理由是：前两者可以脱离宿主单独测试。

**来源与许可**：双驱模型与情绪映射表移植自
`middcom/astrbot_plugin_affection`（AGPL-3.0，作者 middcom / dream / deepseek）。
"""

from .component import EmotionComponent
from .models import (
    AFFECTION_MAX,
    AFFECTION_MIN,
    DEFAULT_AFFECTION,
    DEFAULT_DRIVE,
    DRIVE_MAX,
    DRIVE_MIN,
    EmotionDeltas,
    EmotionSnapshot,
    SelfState,
    UserEmotionState,
    clamp,
)
from .tables import get_emotion_description

__all__ = [
    "AFFECTION_MAX",
    "AFFECTION_MIN",
    "DEFAULT_AFFECTION",
    "DEFAULT_DRIVE",
    "DRIVE_MAX",
    "DRIVE_MIN",
    "EmotionComponent",
    "EmotionDeltas",
    "EmotionSnapshot",
    "SelfState",
    "UserEmotionState",
    "clamp",
    "get_emotion_description",
]
