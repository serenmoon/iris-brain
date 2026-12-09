"""会话身份：把「这是哪个会话」收敛成一个不可变值对象。

## 为什么需要它

在此之前，会话身份以三种互不相同的形式在代码里流传：

| 形式 | 来源 | 例 |
| --- | --- | --- |
| `adapter.get_session_id(event)` | `platform/base.py` | `987654321` / `private:123` |
| `event.unified_msg_origin` | 宿主 | `telegram:FriendMessage:123` |
| 各自拼字符串 | `main.py` / `persona_evolution` | `private:{umo}` |

三者语义相关但格式不同，调用方需要**记住**哪个函数在什么场景返回什么，
并且无法从签名看出「这个字符串是宿主键还是内部键」。`SessionRef` 的作用是
把三种表示同时显式化，让「用哪一个」成为类型上的选择而不是记忆负担。

## 关键约束：`key` 必须与旧格式逐字节一致

`SessionRef.key` 刻意复刻 `adapter.get_session_id()` 的输出：
群聊为群号，私聊为 ``private:<user_id>``。

原因是**这个键已经落盘**：L2 记忆的 ``metadata.group_id``、L1 发件箱的
``group_id`` 列、图像记忆的 ``session_id`` 都存过它。一旦改格式，
既有数据会全部对不上——那是一次数据迁移，不是一次重构。

因此本模块提供两个键：

- ``key``：与历史完全一致的内部键，**默认使用这个**；
- ``platform_key()``：带平台前缀的键，用于避免
  「Telegram 用户 123」与「QQ 用户 123」共用一个私聊会话。
  历史数据没有平台信息，所以它**不是**默认值，只供新增代码显式选择。
"""

from dataclasses import dataclass
from enum import Enum
from typing import Any, Dict, Optional

# 私聊会话键前缀：私聊事件没有群 ID，按会话隔离的组件（如 L1 缓冲）
# 使用 f"{PRIVATE_SESSION_PREFIX}{user_id}" 作为会话键，
# 避免所有私聊用户混入同一个空字符串队列。
#
# 定义在这里而不是 platform/base.py，是为了让 SessionRef 成为唯一的
# 格式权威；platform 层从这里导入，避免两处各写一份常量。
PRIVATE_SESSION_PREFIX = "private:"

# 宿主 unified_msg_origin 的 message_type 取值
_UMO_GROUP = "GroupMessage"
_UMO_FRIEND = "FriendMessage"


class SessionKind(str, Enum):
    """会话类型。"""

    GROUP = "group"
    PRIVATE = "private"
    OTHER = "other"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class SessionRef:
    """一次会话的身份。

    不可变：会话身份在一条消息的处理链路里不该被改写。需要派生时用
    ``with_*`` 或重新构造。

    Attributes:
        platform: 平台标识（telegram / qq_official / generic / cron 等），
            可能为空（未知平台）。
        kind: 会话类型。
        group_id: 群号；私聊为空。
        user_id: 发送者 ID；群聊也有值（发送者），但群聊的会话键不用它。
        umo: 宿主 ``unified_msg_origin``；构造时未提供则为空。
    """

    platform: str = ""
    kind: SessionKind = SessionKind.UNKNOWN
    group_id: str = ""
    user_id: str = ""
    umo: str = ""

    # ------------------------------------------------------------------
    # 构造
    # ------------------------------------------------------------------

    @classmethod
    def from_event(cls, adapter: Any, event: Any) -> "SessionRef":
        """从平台适配器与事件构造。

        判定顺序刻意与 ``PlatformAdapter.get_session_id`` 保持一致：
        **先看群号**，有群号即群聊，否则按私聊处理。这样 ``key`` 与旧
        实现逐字节相同。

        Args:
            adapter: 平台适配器（提供 get_group_id / get_user_id /
                get_platform_name）。
            event: AstrMessageEvent。

        Returns:
            SessionRef；标识全不可得时 kind 为 UNKNOWN 且 key 为空串。
        """
        group_id = _safe_call(adapter, "get_group_id", event)
        user_id = _safe_call(adapter, "get_user_id", event)
        platform = _safe_call(adapter, "get_platform_name", event)
        umo = _safe_attr(event, "unified_msg_origin")

        if group_id:
            kind = SessionKind.GROUP
        elif user_id:
            kind = SessionKind.PRIVATE
        else:
            kind = SessionKind.UNKNOWN

        return cls(
            platform=platform,
            kind=kind,
            group_id=group_id,
            user_id=user_id,
            umo=umo,
        )

    @classmethod
    def from_umo(cls, umo: str, user_id: str = "") -> "SessionRef":
        """从宿主 ``unified_msg_origin`` 解析。

        宿主格式为 ``platform:message_type:session_id``，其中 ``session_id``
        自身可含冒号（宿主用 ``split(":", 2)`` 解析），因此这里同样最多切两刀。

        注意：**umo 无法区分「这是私聊还是群聊的会话键」以外的东西**——
        ``session_id`` 在群聊里是群号、在私聊里是用户 ID，因此解析出的
        ``group_id`` / ``user_id`` 依赖 ``message_type``。

        Args:
            umo: 宿主 unified_msg_origin。
            user_id: 已知的发送者 ID（umo 的私聊段可能不是发送者，
                例如某些平台会话 ID 与用户 ID 不同）。留空则用 umo 的
                session 段回填。

        Returns:
            SessionRef；格式不合法时 kind 为 UNKNOWN 且 key 为空串。
        """
        text = (umo or "").strip()
        if not text:
            return cls()

        parts = text.split(":", 2)
        if len(parts) != 3:
            return cls(umo=text)

        platform, message_type, session_id = parts
        if message_type == _UMO_GROUP:
            return cls(
                platform=platform,
                kind=SessionKind.GROUP,
                group_id=session_id,
                user_id=user_id,
                umo=text,
            )
        if message_type == _UMO_FRIEND:
            return cls(
                platform=platform,
                kind=SessionKind.PRIVATE,
                group_id="",
                user_id=user_id or session_id,
                umo=text,
            )
        return cls(
            platform=platform,
            kind=SessionKind.OTHER,
            user_id=user_id,
            umo=text,
        )

    # ------------------------------------------------------------------
    # 键
    # ------------------------------------------------------------------

    @property
    def key(self) -> str:
        """内部会话键（与历史 ``get_session_id`` 逐字节一致）。

        群聊返回群号；私聊返回 ``private:<user_id>``；无法判定时为空串。
        """
        if self.kind is SessionKind.GROUP and self.group_id:
            return self.group_id
        if self.kind is SessionKind.PRIVATE and self.user_id:
            return f"{PRIVATE_SESSION_PREFIX}{self.user_id}"
        return ""

    def platform_key(self) -> str:
        """带平台前缀的会话键，可避免跨平台 ID 碰撞。

        **不是默认键**：历史落盘数据没有平台信息，切换会让既有数据孤儿化。
        仅新代码在明确需要平台隔离时使用。

        Returns:
            形如 ``telegram:private:123``；平台或键缺失时退化为 ``key``。
        """
        base = self.key
        if not base:
            return ""
        return f"{self.platform}:{base}" if self.platform else base

    # ------------------------------------------------------------------
    # 判定与展示
    # ------------------------------------------------------------------

    @property
    def is_group(self) -> bool:
        return self.kind is SessionKind.GROUP

    @property
    def is_private(self) -> bool:
        return self.kind is SessionKind.PRIVATE

    @property
    def is_empty(self) -> bool:
        """会话键是否不可用（组件应当跳过隔离写入）。"""
        return not self.key

    @property
    def scope_label(self) -> str:
        """人类可读作用域标签：``群987654321`` / ``私聊`` / ``未知会话``。"""
        if self.is_group:
            return f"群{self.group_id}"
        if self.is_private:
            return "私聊"
        return "未知会话"

    def to_dict(self) -> Dict[str, str]:
        """扁平字典，供运行日志与 Dashboard 使用。"""
        return {
            "platform": self.platform,
            "kind": self.kind.value,
            "group_id": self.group_id,
            "user_id": self.user_id,
            "session_key": self.key,
            "umo": self.umo,
        }

    def __bool__(self) -> bool:
        return not self.is_empty


# ----------------------------------------------------------------------
# 内部工具：宿主对象字段缺失时降级，不抛异常
# ----------------------------------------------------------------------


def _safe_call(target: Any, method: str, *args: Any) -> str:
    """调用适配器方法，失败或为空时返回空串。"""
    if target is None:
        return ""
    func = getattr(target, method, None)
    if not callable(func):
        return ""
    try:
        value = func(*args)
    except Exception:
        return ""
    return str(value).strip() if value else ""


def _safe_attr(target: Any, name: str) -> str:
    """读取属性，失败或为空时返回空串。"""
    if target is None:
        return ""
    try:
        value = getattr(target, name, "")
    except Exception:
        return ""
    return str(value).strip() if value else ""


def event_umo(event: Any) -> str:
    """读取事件的 ``unified_msg_origin``，缺失或异常时返回空串。

    宿主 API（会话管理、配置查询）仍要原始 umo 字符串，因此保留这个
    「只取值」的入口；但取值方式只在这里定义一次，避免各模块各写一遍
    ``getattr(event, "unified_msg_origin", "")``。

    Args:
        event: 消息事件。

    Returns:
        umo 字符串，不可得时为空串。
    """
    return _safe_attr(event, "unified_msg_origin")


def resolve_session(
    adapter: Any, event: Any, *, overrides: Optional[Dict[str, str]] = None
) -> SessionRef:
    """便捷入口：从事件解析会话身份，可选覆盖字段。

    ``overrides`` 用于调用方已经知道更准确的标识（例如从数据库读出的
    user_id）而不想重新解析事件的场景。

    Args:
        adapter: 平台适配器。
        event: 消息事件。
        overrides: 覆盖字段（platform/group_id/user_id/umo）。

    Returns:
        SessionRef。
    """
    ref = SessionRef.from_event(adapter, event)
    if not overrides:
        return ref

    data = {
        "platform": ref.platform,
        "kind": ref.kind,
        "group_id": ref.group_id,
        "user_id": ref.user_id,
        "umo": ref.umo,
    }
    for key, value in overrides.items():
        if key in data and value is not None:
            data[key] = value
    return SessionRef(**data)


__all__ = [
    "PRIVATE_SESSION_PREFIX",
    "SessionKind",
    "SessionRef",
    "event_umo",
    "resolve_session",
]
