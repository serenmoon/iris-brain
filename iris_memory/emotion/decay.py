"""情绪衰减：让当前值按二次曲线回归基线。

为什么是二次而非指数：情绪的自然消退是**先慢后快再停**的——
刚被激怒时短时间内还在气头上，随后快速平复，最后缓慢收尾。
二次曲线 `y = d * (1 - (x/n)^2)` 正好描述这个形状。

移植自 `middcom/astrbot_plugin_affection`（AGPL-3.0），算法未改动。
"""

from .models import DRIVE_MAX, DRIVE_MIN, UserEmotionState, clamp


def compute_decay(
    elapsed_hours: float,
    initial_deviation: float,
    duration_hours: float,
) -> float:
    """计算应向基线恢复的修正增量。

    公式（二次衰减）::

        y(x) = initial_deviation * (1 - (x/n)^2)

    当前值 = 基线 + y(x)，故经过 x 小时后应施加的增量为
    ``-initial_deviation * (x/n)^2``。

    Args:
        elapsed_hours: 自事件开始经过的小时数。
        initial_deviation: 初始偏离量 = current - base。
        duration_hours: 完全恢复所需时长（小时）。

    Returns:
        应加到当前值上的修正量 delta。当 ``elapsed_hours >= duration_hours``
        时返回 ``-initial_deviation``，即完全回到基线。
    """
    if duration_hours <= 0:
        duration_hours = 0.5
    if elapsed_hours >= duration_hours:
        return -initial_deviation
    ratio = elapsed_hours / duration_hours
    return -(initial_deviation * (ratio**2))


def apply_drive_decay(
    current: float,
    base: float,
    elapsed_hours: float,
    duration_hours: float,
) -> float:
    """对单个驱力值应用衰减并钳制到合法区间。

    Args:
        current: 当前值。
        base: 基线值。
        elapsed_hours: 距离上次更新经过的小时数。
        duration_hours: 衰减周期。

    Returns:
        衰减后的新值，已钳制到 ``[DRIVE_MIN, DRIVE_MAX]``。
    """
    deviation = current - base
    if abs(deviation) < 0.001:
        return current
    delta = compute_decay(elapsed_hours, deviation, duration_hours)
    return clamp(current + delta, DRIVE_MIN, DRIVE_MAX)


def decay_user_state(
    state: UserEmotionState,
    now: float,
    duration_hours: float,
) -> bool:
    """对用户状态的两个驱力做衰减，原地修改。

    Args:
        state: 用户情绪状态（会被修改）。
        now: 当前时间戳（秒）。
        duration_hours: 衰减周期。

    Returns:
        是否有值发生变化。
    """
    last = state.last_update or now
    elapsed_hours = max(0.0, (now - last) / 3600.0)
    changed = False

    new_libido = apply_drive_decay(
        state.current_libido, state.base_libido, elapsed_hours, duration_hours
    )
    if abs(new_libido - state.current_libido) > 0.0001:
        state.current_libido = new_libido
        changed = True

    new_aggression = apply_drive_decay(
        state.current_aggression,
        state.base_aggression,
        elapsed_hours,
        duration_hours,
    )
    if abs(new_aggression - state.current_aggression) > 0.0001:
        state.current_aggression = new_aggression
        changed = True

    if changed:
        state.last_update = now
    return changed


def apply_deltas(
    state: UserEmotionState,
    deltas: dict,
    sensitivity: float,
    now: float,
) -> None:
    """把潜意识 LLM 的增量应用到用户状态（原地修改）。

    三层保护，防止单条消息造成情绪暴涨暴跌：

    1. **敏感度缩放**：``sensitivity = modify_sensitivity/100 * intensity``；
    2. **单轮上限**：驱力 ±3.0、好感 ±5.0；
    3. **基线惯性**：初印象阶段（轮次 ≤ 10）基线系数 1.0，之后降到 0.2。

    Args:
        state: 用户情绪状态（会被修改）。
        deltas: `EmotionDeltas.to_dict()` 的结果。
        sensitivity: 已含场景强度的有效敏感度。
        now: 当前时间戳。
    """
    turn = state.turn_count

    libido_change = clamp(
        deltas.get("libido_other_delta", 0.0) * sensitivity, -3.0, 3.0
    )
    state.current_libido = clamp(
        state.current_libido + libido_change, DRIVE_MIN, DRIVE_MAX
    )

    aggression_change = clamp(
        deltas.get("aggression_other_delta", 0.0) * sensitivity, -3.0, 3.0
    )
    state.current_aggression = clamp(
        state.current_aggression + aggression_change, DRIVE_MIN, DRIVE_MAX
    )

    affection_change = clamp(
        deltas.get("affection_delta", 0.0) * sensitivity, -5.0, 5.0
    )
    state.affection = clamp(state.affection + affection_change, 0.0, 100.0)

    # 初印象规则：前 10 轮基线可明显移动，之后几乎锁定
    base_coef = 1.0 if turn <= 10 else 0.2
    state.base_libido = clamp(
        state.base_libido + deltas.get("base_libido_other_delta", 0.0) * base_coef,
        DRIVE_MIN,
        DRIVE_MAX,
    )
    state.base_aggression = clamp(
        state.base_aggression
        + deltas.get("base_aggression_other_delta", 0.0) * base_coef,
        DRIVE_MIN,
        DRIVE_MAX,
    )

    state.turn_count = turn + 1
    state.last_interaction = now
    state.last_update = now
    state.idle_triggered = False
