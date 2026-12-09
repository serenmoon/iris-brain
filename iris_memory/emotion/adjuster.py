"""潜意识：用一次轻量 LLM 调用把「这条消息对我的情绪影响」翻译成数值增量。

移植自 `middcom/astrbot_plugin_affection`（AGPL-3.0）。相对原实现有三处适配：

1. **LLM 通道**：改用 `iris_memory.llm.LLMManager.generate()`，
   而不是宿主的 `context.llm_generate` —— 与「推断层收归大脑」的方向一致；
2. **历史来源**：由调用方传入对话片段，不直接依赖宿主 `conversation_manager`；
3. **失败语义**：任何异常都返回中性增量而不是抛错，情绪更新永远不阻断主对话。
"""

import json
import re
from typing import Optional

from ..core import get_logger
from .models import EmotionDeltas, SelfState, UserEmotionState

logger = get_logger("emotion.adjuster")

_SYSTEM_PROMPT = "你是一个情绪数值调节器，只输出 JSON，不添加任何解释。"

_IDLE_SYSTEM_PROMPT = "你是一个情绪数值调节器，只输出 JSON。"


class UnconsciousAdjuster:
    """把一段对话翻译成情绪增量建议。

    Args:
        llm_manager: 大脑的 LLM 管理器，需提供
            ``async generate(prompt, module=..., provider_id=...) -> str``。
        provider_id: 指定 Provider；留空走默认。
        logger_enabled: 是否输出调试日志。
    """

    def __init__(
        self,
        llm_manager,
        provider_id: Optional[str] = None,
        logger_enabled: bool = False,
    ):
        self._llm = llm_manager
        self._provider_id = provider_id or None
        self._debug = logger_enabled

    async def analyze_and_adjust(
        self,
        user_state: UserEmotionState,
        self_state: SelfState,
        history: str,
        latest_msg: str,
        turn_count: int,
    ) -> EmotionDeltas:
        """分析一条用户消息并给出情绪增量建议。

        Args:
            user_state: 当前用户情绪状态。
            self_state: 当前自身情绪状态。
            history: 最近对话历史文本（会被截断到 2000 字符）。
            latest_msg: 用户最新消息。
            turn_count: 当前轮次。

        Returns:
            钳制后的情绪增量；LLM 不可用或解析失败时返回中性增量。
        """
        prompt = self._build_prompt(
            user_state, self_state, history, latest_msg, turn_count
        )
        try:
            text = await self._generate(prompt, _SYSTEM_PROMPT)
            deltas = self._parse_json(text)
            deltas = _clamp_deltas(deltas, turn_count)
            return _ensure_non_zero_current_deltas(deltas, user_state.affection)
        except Exception as exc:
            logger.warning(f"潜意识情绪分析失败，使用中性增量：{exc}")
            return EmotionDeltas()

    async def analyze_idle(self, elapsed_hours: float) -> Optional[EmotionDeltas]:
        """判断长时间未互动是否引起情绪波动。

        Args:
            elapsed_hours: 未互动小时数。

        Returns:
            增量建议；LLM 不可用时返回 None（调用方应跳过本次调整）。
        """
        prompt = self._build_idle_prompt(elapsed_hours)
        try:
            text = await self._generate(prompt, _IDLE_SYSTEM_PROMPT)
            return _parse_idle_json(text)
        except Exception as exc:
            logger.debug(f"空闲情绪分析失败：{exc}")
            return None

    async def _generate(self, prompt: str, system_prompt: str) -> str:
        """调用大脑的 LLM 通道。

        用 ``generate_direct`` 而非 ``generate``，原因有二：

        1. 只有它透传 ``system_prompt``（``generate`` 会静默丢弃）；
        2. 它绕过 ``on_llm_request`` 钩子——情绪分析若走钩子，
           会再次触发情绪注入，形成递归。
        """
        if self._llm is None:
            raise RuntimeError("LLMManager 不可用")
        return await self._llm.generate_direct(
            prompt=prompt,
            module="emotion_unconscious",
            provider_id=self._provider_id,
            system_prompt=system_prompt,
        )

    # ------------------------------------------------------------------
    # 提示词
    # ------------------------------------------------------------------

    def _build_prompt(
        self,
        user_state: UserEmotionState,
        self_state: SelfState,
        history: str,
        latest_msg: str,
        turn_count: int,
    ) -> str:
        history_snippet = history[-2000:] if len(history) > 2000 else history
        return f"""你是潜意识的数值调节器。根据用户最新消息和对话历史，分析对机器人情绪的影响。

**重要规则**：
1. 必须对"他力比多"和"他攻击性"的当前值给出调整增量（允许零值 0.0），增量方向必须符合消息情感。
2. 增量方向必须与消息情感严格一致：
   - 纯友善/关心/赞美/感谢 → 他力比多正增量，攻击性负增量或零，绝不升正。
   - 批评/指责/冷漠/拒绝/贬低 → 他力比多负增量，攻击性正增量。
   - 悲伤/无助/自我否定 → 他力比多正增量（安慰欲），攻击性负增量；除非用户攻击机器人则攻击性正增量。
   - 调侃/玩笑无恶意 → 他力比多微升或持平，攻击性微升（+0.05~+0.1）。
   - 长时间未互动且无合理理由（如白天无故消失）→ 攻击性正增量（微恼），他力比多负增量。
   - 道别但语气温暖、表达美好祝愿 → 他力比多大幅正增量，攻击性大幅负增量。
3. 同时评估本次互动是否影响长期印象（基线值）：
   - 对他人的基线（原他力比多/原他攻击性）：当前是第 {turn_count} 轮对话。
     * 若 turn_count <= 10，基线变化可以较明显（增量范围 -1.5 ~ +1.5）。
     * 若 turn_count > 10，基线变化必须极小（增量范围 -0.2 ~ +0.2），因为初印象已形成。
   - 对自身的基线（原自力比多/原自攻击性）：始终很难改变，增量范围 -0.2 ~ +0.2。
4. 好感度变化范围 -0.5 ~ +0.5。
5. 场景强度识别（intensity 字段）：
   - 高强度（2.0）：生死离别、深爱表白、极度崇拜、仇恨爆发、自毁倾诉、重大牺牲
   - 中强度（1.0）：普通争执、日常关心、常规互动
   - 低强度（0.5）：寒暄、中性闲聊、无关话题、简单应答

**常见消息类型与推荐增量（参考）**：
- "你好"/"在吗" → 中性闲聊，intensity=0.5，增量 ≈ 0.0
- "你还好吗？"/"加油"/"谢谢你" → 纯友善，他力比多 +0.3~+0.8，他攻击性 -0.1~0.0
- "你真聪明"/"好厉害" → 赞美，他力比多 +0.5~+1.0，他攻击性 0.0~-0.2
- "你今天怎么不说话" → 关心，他力比多 +0.2~+0.5，他攻击性 0.0
- "你笨死了"/"滚" → 批评，他力比多 -0.5~-1.5，他攻击性 +0.3~+1.0
- "哈哈你好好笑" → 调侃，他力比多 +0.1~+0.3，他攻击性 +0.05~+0.15

当前状态：
- 对话轮次：第 {turn_count} 轮
- 好感度：{user_state.affection:.1f}/100
- 对他基线：原他力比多 {user_state.base_libido:.1f}，原他攻击性 {user_state.base_aggression:.1f}
- 对他当前：他力比多 {user_state.current_libido:.1f}，他攻击性 {user_state.current_aggression:.1f}
- 对己基线：原自力比多 {self_state.base_libido:.1f}，原自攻击性 {self_state.base_aggression:.1f}
- 对己当前：自力比多 {self_state.current_libido:.1f}，自攻击性 {self_state.current_aggression:.1f}

最近对话历史：
{history_snippet}

用户最新消息：{latest_msg}

请输出 JSON 格式（仅输出 JSON，不要任何其他文字或解释）：
{{
  "libido_other_delta": 0.0,
  "aggression_other_delta": 0.0,
  "libido_self_delta": 0.0,
  "aggression_self_delta": 0.0,
  "affection_delta": 0.0,
  "base_libido_other_delta": 0.0,
  "base_aggression_other_delta": 0.0,
  "base_libido_self_delta": 0.0,
  "base_aggression_self_delta": 0.0,
  "intensity": 1.0
}}
"""

    def _build_idle_prompt(self, elapsed_hours: float) -> str:
        return f"""用户已经 {elapsed_hours:.1f} 小时没有和机器人互动了。请分析这种情况是否会让机器人产生情绪波动。
例如：若是深夜睡觉时间则无影响；若是白天无故消失可能产生轻微不满。

输出 JSON 格式（仅输出 JSON，不要任何其他文字）：
{{
  "libido_other_delta": 0.0,
  "aggression_other_delta": 0.0,
  "libido_self_delta": 0.0,
  "aggression_self_delta": 0.0
}}

增量范围 -1.0 ~ 1.0。
"""

    def _parse_json(self, text: str) -> EmotionDeltas:
        return _parse_deltas(text)

    # 兼容旧调用写法
    @staticmethod
    def _default_response() -> dict:
        return EmotionDeltas().to_dict()


# ----------------------------------------------------------------------
# 解析与钳制（模块级纯函数，便于单测）
# ----------------------------------------------------------------------


def _extract_json(text: str) -> Optional[dict]:
    """从 LLM 输出里尽力抠出 JSON 对象。"""
    if not text:
        return None
    try:
        parsed = json.loads(text.strip())
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if match:
        try:
            parsed = json.loads(match.group())
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass
    return None


def _parse_deltas(text: str) -> EmotionDeltas:
    """解析完整增量 JSON。"""
    data = _extract_json(text)
    if data is None:
        return EmotionDeltas()
    return EmotionDeltas.from_dict(data)


def _parse_idle_json(text: str) -> Optional[EmotionDeltas]:
    """解析空闲分析 JSON。"""
    data = _extract_json(text)
    if data is None:
        return None
    return EmotionDeltas.from_dict(data)


def _clamp_deltas(deltas: EmotionDeltas, turn_count: int) -> EmotionDeltas:
    """钳制增量，防止 LLM 返回极端值导致情绪暴涨暴跌。

    基线增量按初印象规则分档：轮次 ≤ 10 时他方基线可动 ±1.5，之后 ±0.2；
    自身基线恒为 ±0.2。场景强度钳制在 0.5~2.0。
    """
    deltas.libido_other_delta = _c(deltas.libido_other_delta, -1.0, 1.0)
    deltas.aggression_other_delta = _c(deltas.aggression_other_delta, -1.0, 1.0)
    deltas.libido_self_delta = _c(deltas.libido_self_delta, -1.0, 1.0)
    deltas.aggression_self_delta = _c(deltas.aggression_self_delta, -1.0, 1.0)
    deltas.affection_delta = _c(deltas.affection_delta, -1.0, 1.0)

    if turn_count <= 10:
        deltas.base_libido_other_delta = _c(
            deltas.base_libido_other_delta, -1.5, 1.5
        )
        deltas.base_aggression_other_delta = _c(
            deltas.base_aggression_other_delta, -1.5, 1.5
        )
    else:
        deltas.base_libido_other_delta = _c(
            deltas.base_libido_other_delta, -0.2, 0.2
        )
        deltas.base_aggression_other_delta = _c(
            deltas.base_aggression_other_delta, -0.2, 0.2
        )

    deltas.base_libido_self_delta = _c(deltas.base_libido_self_delta, -0.2, 0.2)
    deltas.base_aggression_self_delta = _c(
        deltas.base_aggression_self_delta, -0.2, 0.2
    )
    deltas.intensity = _c(deltas.intensity, 0.5, 2.0)
    return deltas


def _ensure_non_zero_current_deltas(
    deltas: EmotionDeltas, affection: float
) -> EmotionDeltas:
    """若两个当前驱力增量都为零，按好感度给一个极小方向，避免情绪完全僵死。

    仅在 LLM 未给出方向时兜底，不覆盖非零值。
    """
    for attr in ("libido_other_delta", "aggression_other_delta"):
        if abs(getattr(deltas, attr)) < 0.001:
            if affection > 60:
                setattr(deltas, attr, 0.05)
            elif affection < 40:
                setattr(deltas, attr, -0.05)
            else:
                setattr(deltas, attr, 0.02)
    return deltas


def _c(value: float, lo: float, hi: float) -> float:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return 0.0
    return max(lo, min(hi, v))
