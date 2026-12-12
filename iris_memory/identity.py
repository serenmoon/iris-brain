"""
Iris Chat Memory - 用户身份映射

AstrBot 内置 webchat 把登录名同时填入 user_id 和 nickname，同一个人在
网页面板与 IM 平台上因此是两个 user_id。平台不提供两者的对应关系，
只能由管理员通过 ``identity.user_id_aliases`` 显式声明。

配置语义是 **{源 ID: 目标 ID}**：``resolve_user_id(raw)`` 把源映射成目标。
方向写反会让真实平台 ID 被归一成昵称，检索走进空桶、历史数据「看不见」。
由于两个方向在语法上都合法，仅靠类型检查无法发现，因此本模块在解析时
做一次方向自检（见 ``_warn_suspicious_direction``）。
"""

import json
from functools import lru_cache
from typing import Any, Dict, List

from .core import get_logger

logger = get_logger("platform.identity")


def _normalize_aliases(raw: dict) -> Dict[str, str]:
    aliases = {str(k).strip(): str(v).strip() for k, v in raw.items()}
    return {source: target for source, target in aliases.items() if source and target}


def _looks_like_platform_id(value: str) -> bool:
    """判断一个 ID 是否像平台原始 ID（纯数字或纯 ASCII 标识符）

    平台 ID（QQ 号、Telegram user id、openid 等）通常是纯数字或纯 ASCII；
    而 webchat 登录名往往是昵称，含中文、空格或其他非 ASCII 字符。
    仅用于方向自检的启发式，不作为硬校验。
    """
    return bool(value) and value.isascii() and not any(ch.isspace() for ch in value)


def _warn_suspicious_direction(aliases: Dict[str, str]) -> List[str]:
    """检查别名方向是否可疑，返回告警文本列表

    典型写反：``{"8495766039": "柠 夏"}`` —— 把真实平台 ID 映射成昵称。
    正确方向应是 ``{"柠 夏": "8495766039"}``。

    判定依据：若「源」像平台 ID 而「目标」不像，方向很可能反了。
    只告警、不纠正——纠正会改变管理员意图，属于数据迁移范畴。

    Args:
        aliases: 归一化后的别名表。

    Returns:
        告警文本列表，空表示未发现可疑方向。
    """
    warnings: List[str] = []
    for source, target in aliases.items():
        if _looks_like_platform_id(source) and not _looks_like_platform_id(target):
            warnings.append(
                f"identity.user_id_aliases 方向可能写反："
                f"「{source}」（像平台 ID）被映射到「{target}」（像昵称）。"
                f"该字段语义是 {{源: 目标}}，通常应为 {{\"{target}\": \"{source}\"}}。"
                f"方向反了会让平台 ID 归一成昵称，检索走进空桶、历史数据看不见。"
            )
    return warnings


@lru_cache(maxsize=8)
def _parse_alias_text(text: str) -> Dict[str, str]:
    # 每条消息会多次解析身份；按配置文本缓存，配置无效时也只告警一次。
    # 注意：缓存键是原始配置文本，因此「改好配置」会产生新键、自动重解析，
    # 不会像缓存解析结果那样把错误状态粘住。
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError as e:
        logger.warning(f"identity.user_id_aliases 不是合法 JSON，已忽略：{e}")
        return {}
    if not isinstance(parsed, dict):
        logger.warning("identity.user_id_aliases 不是 JSON 对象，已忽略")
        return {}
    aliases = _normalize_aliases(parsed)
    for warning in _warn_suspicious_direction(aliases):
        logger.warning(warning)
    return aliases


def parse_user_id_aliases(raw: Any) -> Dict[str, str]:
    """解析别名配置，配置无效时返回空表，不影响消息链路"""
    if isinstance(raw, dict):
        aliases = _normalize_aliases(raw)
        for warning in _warn_suspicious_direction(aliases):
            logger.warning(warning)
        return aliases
    if isinstance(raw, str) and raw.strip():
        return _parse_alias_text(raw)
    return {}


def resolve_user_id(raw_id: str) -> str:
    """按别名配置返回规范 user_id，未命中时原样返回"""
    from .config import get_config

    try:
        aliases = parse_user_id_aliases(get_config().get("identity.user_id_aliases", ""))
    except RuntimeError:
        return raw_id  # 配置尚未初始化
    return aliases.get(raw_id, raw_id)
