"""情绪中枢的数据模型。

情绪有**两个时间尺度**，对应脑区两个部分：

- **基线（base）**：长期倾向，「我在他面前通常是什么状态」。
  属额叶（人格/动机倾向），变化极慢，受初印象规则约束。
- **当前（current）**：此刻状态，「这条消息把我推到了哪」。
  属颞叶（情绪反应），变化快，按二次函数衰减回基线。

双驱模型源自弗洛伊德心理动力学：
- **力比多（libido）**：生本能/爱欲/亲近欲
- **攻击性（aggression）**：死本能/敌意/破坏欲

两者各有两个对象：
- **对他（other）**：对当前对话用户的驱力
- **对己（self）**：机器人自身的驱力状态

数值范围：力比多/攻击性 0~50，好感度 0~100。
"""

from dataclasses import dataclass, field
from typing import Any, Dict


# 数值边界
DRIVE_MIN = 0.0
DRIVE_MAX = 50.0
AFFECTION_MIN = 0.0
AFFECTION_MAX = 100.0

# 基线/当前初值
DEFAULT_DRIVE = 25.0
DEFAULT_AFFECTION = 50.0


@dataclass
class SelfState:
    """机器人自身的双驱状态（全局，与具体用户无关）。

    Attributes:
        base_libido: 自力比多基线
        base_aggression: 自攻击性基线
        current_libido: 自力比多当前值
        current_aggression: 自攻击性当前值
        last_update: 上次更新时间戳
    """

    base_libido: float = DEFAULT_DRIVE
    base_aggression: float = DEFAULT_DRIVE
    current_libido: float = DEFAULT_DRIVE
    current_aggression: float = DEFAULT_DRIVE
    last_update: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "base_libido": self.base_libido,
            "base_aggression": self.base_aggression,
            "current_libido": self.current_libido,
            "current_aggression": self.current_aggression,
            "last_update": self.last_update,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "SelfState":
        return cls(
            base_libido=_f(data.get("base_libido"), DEFAULT_DRIVE),
            base_aggression=_f(data.get("base_aggression"), DEFAULT_DRIVE),
            current_libido=_f(data.get("current_libido"), DEFAULT_DRIVE),
            current_aggression=_f(data.get("current_aggression"), DEFAULT_DRIVE),
            last_update=_f(data.get("last_update"), 0.0),
        )


@dataclass
class UserEmotionState:
    """机器人对某个用户的双驱状态与好感度。

    Attributes:
        user_id: 用户标识（已经过身份映射归一）
        persona_id: 人格标识，用于隔离
        base_libido: 对他力比多基线（长期印象）
        base_aggression: 对他攻击性基线
        current_libido: 对他力比多当前值
        current_aggression: 对他攻击性当前值
        affection: 好感度 0~100
        turn_count: 累计对话轮次
        last_interaction: 上次互动时间戳
        last_update: 上次数值更新时间戳
        idle_triggered: 本轮空闲是否已触发过潜意识分析
    """

    user_id: str
    persona_id: str = "default"
    base_libido: float = DEFAULT_DRIVE
    base_aggression: float = DEFAULT_DRIVE
    current_libido: float = DEFAULT_DRIVE
    current_aggression: float = DEFAULT_DRIVE
    affection: float = DEFAULT_AFFECTION
    turn_count: int = 0
    last_interaction: float = 0.0
    last_update: float = 0.0
    idle_triggered: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "user_id": self.user_id,
            "persona_id": self.persona_id,
            "base_libido": self.base_libido,
            "base_aggression": self.base_aggression,
            "current_libido": self.current_libido,
            "current_aggression": self.current_aggression,
            "affection": self.affection,
            "turn_count": self.turn_count,
            "last_interaction": self.last_interaction,
            "last_update": self.last_update,
            "idle_triggered": self.idle_triggered,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "UserEmotionState":
        return cls(
            user_id=str(data.get("user_id") or ""),
            persona_id=str(data.get("persona_id") or "default"),
            base_libido=_f(data.get("base_libido"), DEFAULT_DRIVE),
            base_aggression=_f(data.get("base_aggression"), DEFAULT_DRIVE),
            current_libido=_f(data.get("current_libido"), DEFAULT_DRIVE),
            current_aggression=_f(data.get("current_aggression"), DEFAULT_DRIVE),
            affection=_f(data.get("affection"), DEFAULT_AFFECTION),
            turn_count=int(_f(data.get("turn_count"), 0)),
            last_interaction=_f(data.get("last_interaction"), 0.0),
            last_update=_f(data.get("last_update"), 0.0),
            idle_triggered=bool(data.get("idle_triggered", False)),
        )


@dataclass
class EmotionDeltas:
    """潜意识 LLM 给出的情绪增量建议。

    所有字段都是**建议值**，应用前会经过钳制与敏感度缩放。
    """

    libido_other_delta: float = 0.0
    aggression_other_delta: float = 0.0
    libido_self_delta: float = 0.0
    aggression_self_delta: float = 0.0
    affection_delta: float = 0.0
    base_libido_other_delta: float = 0.0
    base_aggression_other_delta: float = 0.0
    base_libido_self_delta: float = 0.0
    base_aggression_self_delta: float = 0.0
    intensity: float = 1.0

    def to_dict(self) -> Dict[str, float]:
        return {
            "libido_other_delta": self.libido_other_delta,
            "aggression_other_delta": self.aggression_other_delta,
            "libido_self_delta": self.libido_self_delta,
            "aggression_self_delta": self.aggression_self_delta,
            "affection_delta": self.affection_delta,
            "base_libido_other_delta": self.base_libido_other_delta,
            "base_aggression_other_delta": self.base_aggression_other_delta,
            "base_libido_self_delta": self.base_libido_self_delta,
            "base_aggression_self_delta": self.base_aggression_self_delta,
            "intensity": self.intensity,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "EmotionDeltas":
        return cls(
            libido_other_delta=_f(data.get("libido_other_delta"), 0.0),
            aggression_other_delta=_f(data.get("aggression_other_delta"), 0.0),
            libido_self_delta=_f(data.get("libido_self_delta"), 0.0),
            aggression_self_delta=_f(data.get("aggression_self_delta"), 0.0),
            affection_delta=_f(data.get("affection_delta"), 0.0),
            base_libido_other_delta=_f(data.get("base_libido_other_delta"), 0.0),
            base_aggression_other_delta=_f(
                data.get("base_aggression_other_delta"), 0.0
            ),
            base_libido_self_delta=_f(data.get("base_libido_self_delta"), 0.0),
            base_aggression_self_delta=_f(data.get("base_aggression_self_delta"), 0.0),
            intensity=_f(data.get("intensity"), 1.0),
        )


@dataclass
class EmotionSnapshot:
    """一次情绪读取的完整快照，供注入与调试使用。

    Attributes:
        description: `tables.get_emotion_description()` 的返回字典
        user: 用户状态
        self_state: 机器人自身状态
        text: 已格式化的注入文本（可能为空）
    """

    description: Dict[str, Any] = field(default_factory=dict)
    user: UserEmotionState | None = None
    self_state: SelfState | None = None
    text: str = ""


def _f(value: Any, default: float) -> float:
    """安全转 float，失败返回默认值。"""
    try:
        return float(value)
    except (TypeError, ValueError):
        return float(default)


def clamp(value: float, lo: float, hi: float) -> float:
    """把值限制在 [lo, hi] 区间。"""
    return max(lo, min(hi, value))
