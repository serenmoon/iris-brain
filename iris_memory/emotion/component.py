"""情绪中枢组件：把双驱模型接入大脑的组件体系。

职责：

1. **持有状态**：通过 `EmotionStorage` 持久化自身与每个用户的双驱/好感度；
2. **产出文本**：把数值经 `tables.get_emotion_description()` 转成可注入的情绪描述；
3. **潜意识更新**：用 `UnconsciousAdjuster` 把一条消息翻译成数值增量；
4. **时间衰减**：由 `tasks.TaskScheduler` 周期调用 `tick_decay()` 让当前值回归基线。

本组件**不直接注入** LLM 请求——注入由 `core/llm_request_hook` 统一调度，
以保持「钩子层是唯一翻译点」的边界规则。
"""

import time
from typing import Any, Dict, List, Optional

from ..core import Component, get_logger
from . import tables
from .adjuster import UnconsciousAdjuster
from .decay import apply_deltas, decay_user_state
from .models import (
    DEFAULT_AFFECTION,
    DEFAULT_DRIVE,
    DRIVE_MAX,
    DRIVE_MIN,
    EmotionSnapshot,
    SelfState,
    UserEmotionState,
    clamp,
)
from .storage import EmotionStorage

logger = get_logger("emotion.component")


class EmotionComponent(Component):
    """情绪中枢。

    Args:
        context: AstrBot Context（用于取配置与 LLM Provider）。
    """

    def __init__(self, context: Any = None):
        super().__init__()
        self._context = context
        self._storage: Optional[EmotionStorage] = None
        self._adjuster: Optional[UnconsciousAdjuster] = None
        self._config = None

    @property
    def name(self) -> str:
        return "emotion"

    # ------------------------------------------------------------------
    # 生命周期
    # ------------------------------------------------------------------

    async def initialize(self) -> None:
        """初始化存储与调节器。"""
        try:
            from ..config import get_config

            config = get_config()
            self._config = config

            if not config.get("emotion.enable"):
                self._init_error = "情绪中枢未启用（emotion.enable=false）"
                self._is_available = False
                return

            persist_dir = config.data_dir / "emotion"
            persist_dir.mkdir(parents=True, exist_ok=True)

            self._storage = EmotionStorage(persist_dir / "emotion.db")
            self._storage.init_schema()

            self._adjuster = UnconsciousAdjuster(
                llm_manager=None,  # 延迟到调用时再取，避免初始化顺序依赖
                provider_id=config.get("emotion.unconscious_provider") or None,
                logger_enabled=bool(config.get("emotion.debug", False)),
            )

            self._is_available = True
            logger.info("情绪中枢初始化成功")

        except Exception as exc:
            self._init_error = f"情绪中枢初始化失败：{exc}"
            self._is_available = False
            logger.error(self._init_error, exc_info=True)

    async def shutdown(self) -> None:
        """关闭存储。"""
        if self._storage is not None:
            self._storage.close()
            self._storage = None
        self._is_available = False

    # ------------------------------------------------------------------
    # 读取
    # ------------------------------------------------------------------

    def get_user_state(
        self, user_id: str, persona_id: str = "default"
    ) -> UserEmotionState:
        """读取用户情绪状态，不存在时按配置构造默认态（不写库）。"""
        if self._storage is None:
            return UserEmotionState(user_id=user_id, persona_id=persona_id)
        state = self._storage.get_user(user_id, persona_id)
        if state is not None:
            return state
        return UserEmotionState(
            user_id=user_id,
            persona_id=persona_id,
            base_libido=self._initial_drive(),
            base_aggression=self._initial_drive(),
            current_libido=self._initial_drive(),
            current_aggression=self._initial_drive(),
            affection=self._initial_affection(),
        )

    def get_self_state(self, persona_id: str = "default") -> SelfState:
        """读取机器人自身状态。"""
        if self._storage is None:
            return SelfState()
        state = self._storage.get_self(persona_id)
        if state.last_update == 0.0:
            # 未初始化过：按配置给初值
            drive = self._initial_drive()
            state = SelfState(
                base_libido=drive,
                base_aggression=drive,
                current_libido=drive,
                current_aggression=drive,
                last_update=time.time(),
            )
        return state

    def snapshot(self, user_id: str, persona_id: str = "default") -> EmotionSnapshot:
        """构造一次完整快照（含可注入文本）。

        文本为空表示注入被关闭或组件不可用，调用方应跳过。

        Args:
            user_id: 已归一化的用户标识。
            persona_id: 人格标识。

        Returns:
            情绪快照。
        """
        if not self._is_available:
            return EmotionSnapshot()

        try:
            user = self.get_user_state(user_id, persona_id)
            self_state = self.get_self_state(persona_id)
            desc = tables.get_emotion_description(
                user.affection,
                user.current_libido,
                user.current_aggression,
                self_state.current_libido,
                self_state.current_aggression,
            )
            text = (
                self._build_emotion_text(desc, user, self_state)
                if self._inject_enabled()
                else ""
            )
            return EmotionSnapshot(
                description=desc, user=user, self_state=self_state, text=text
            )
        except Exception as exc:
            logger.warning(f"构造情绪快照失败：{exc}")
            return EmotionSnapshot()

    # ------------------------------------------------------------------
    # 更新
    # ------------------------------------------------------------------

    async def record_turn(
        self,
        user_id: str,
        persona_id: str,
        latest_message: str,
        history_text: str = "",
    ) -> None:
        """一次对话轮次结束后的潜意识更新。

        首轮只建立记录不做调整（避免初印象被单条消息拉偏）；
        其余轮次调用 LLM 得到增量并应用。任何失败都不抛出。

        Args:
            user_id: 已归一化的用户标识。
            persona_id: 人格标识。
            latest_message: 用户最新消息。
            history_text: 最近对话文本，供 LLM 参考。
        """
        if not self._is_available or self._storage is None:
            return

        try:
            user = self.get_user_state(user_id, persona_id)
            now = time.time()

            # 首轮：只记录，不改数值。
            # 若该用户此前只有画像里的好感度（合并前的老数据），
            # 在此一次性迁入情绪中枢，之后由情绪中枢独占演化。
            if user.turn_count == 0:
                await self._seed_affection_from_profile(user_id, persona_id)
                user = self.get_user_state(user_id, persona_id)
                user.turn_count = 1
                user.last_interaction = now
                user.last_update = now
                self._storage.upsert_user(user)
                return

            llm_manager = self._get_llm_manager()
            if llm_manager is None:
                logger.debug("LLMManager 不可用，跳过潜意识更新")
                return

            self._adjuster = UnconsciousAdjuster(
                llm_manager=llm_manager,
                provider_id=self._config.get("emotion.unconscious_provider") or None,
                logger_enabled=bool(self._config.get("emotion.debug", False)),
            )
            self_state = self.get_self_state(persona_id)

            deltas = await self._adjuster.analyze_and_adjust(
                user, self_state, history_text, latest_message, user.turn_count
            )

            base_sensitivity = float(self._config.get("emotion.sensitivity", 30)) / 100.0
            sensitivity = base_sensitivity * deltas.intensity

            apply_deltas(user, deltas.to_dict(), sensitivity, now)
            self._storage.upsert_user(user)

            # 自身状态：当前值随敏感度变化，基线变化恒为 0.2 系数
            self_state.current_libido = clamp(
                self_state.current_libido + deltas.libido_self_delta * sensitivity,
                DRIVE_MIN,
                DRIVE_MAX,
            )
            self_state.current_aggression = clamp(
                self_state.current_aggression
                + deltas.aggression_self_delta * sensitivity,
                DRIVE_MIN,
                DRIVE_MAX,
            )
            self_state.base_libido = clamp(
                self_state.base_libido + deltas.base_libido_self_delta * 0.2,
                DRIVE_MIN,
                DRIVE_MAX,
            )
            self_state.base_aggression = clamp(
                self_state.base_aggression + deltas.base_aggression_self_delta * 0.2,
                DRIVE_MIN,
                DRIVE_MAX,
            )
            self_state.last_update = now
            self._storage.save_self(self_state, persona_id)

            if self._config.get("emotion.debug", False):
                logger.info(f"情绪更新 user={user_id} 轮次={user.turn_count} {deltas}")

        except Exception as exc:
            logger.warning(f"情绪更新失败（不影响对话）：{exc}")

    async def tick_decay(self) -> Dict[str, int]:
        """对所有 persona 下的用户与自身状态执行一次时间衰减。

        Returns:
            ``{"users": 变更条数, "self": 变更条数}``
        """
        if not self._is_available or self._storage is None:
            return {"users": 0, "self": 0}

        duration = float(self._config.get("emotion.decay_hours", 2.0))
        now = time.time()
        changed_users = 0
        changed_self = 0

        try:
            for persona_id in self._storage.list_personas():
                for state in self._storage.list_users(persona_id):
                    if decay_user_state(state, now, duration):
                        self._storage.upsert_user(state)
                        changed_users += 1

                self_state = self._storage.get_self(persona_id)
                if self_state.last_update:
                    elapsed = max(0.0, (now - self_state.last_update) / 3600.0)
                    before = (
                        self_state.current_libido,
                        self_state.current_aggression,
                    )
                    from .decay import apply_drive_decay

                    self_state.current_libido = apply_drive_decay(
                        self_state.current_libido,
                        self_state.base_libido,
                        elapsed,
                        duration,
                    )
                    self_state.current_aggression = apply_drive_decay(
                        self_state.current_aggression,
                        self_state.base_aggression,
                        elapsed,
                        duration,
                    )
                    if before != (
                        self_state.current_libido,
                        self_state.current_aggression,
                    ):
                        self_state.last_update = now
                        self._storage.save_self(self_state, persona_id)
                        changed_self += 1
        except Exception as exc:
            logger.warning(f"情绪衰减失败：{exc}")

        return {"users": changed_users, "self": changed_self}

    # ------------------------------------------------------------------
    # 管理（供 Web / 命令使用）
    # ------------------------------------------------------------------

    def reset_user(self, user_id: str, persona_id: str = "default") -> bool:
        """把某用户的情绪重置为默认值。"""
        if self._storage is None:
            return False
        drive = self._initial_drive()
        state = UserEmotionState(
            user_id=user_id,
            persona_id=persona_id,
            base_libido=drive,
            base_aggression=drive,
            current_libido=drive,
            current_aggression=drive,
            affection=self._initial_affection(),
            last_interaction=time.time(),
            last_update=time.time(),
        )
        self._storage.upsert_user(state)
        return True

    def delete_user(self, user_id: str, persona_id: Optional[str] = None) -> int:
        """删除用户情绪状态（用户级清除时调用，避免残留）。"""
        if self._storage is None:
            return 0
        return self._storage.delete_user(user_id, persona_id)

    def stats(self, persona_id: str = "default") -> Dict[str, Any]:
        """汇总统计，供面板展示。"""
        if not self._is_available or self._storage is None:
            return {"available": False}
        users = self._storage.list_users(persona_id)
        return {
            "available": True,
            "user_count": len(users),
            "avg_affection": (
                round(sum(u.affection for u in users) / len(users), 2) if users else 0.0
            ),
            "self_state": self._storage.get_self(persona_id).to_dict(),
        }

    def list_users(
        self, persona_id: str = "default", limit: int = 200
    ) -> List[Dict[str, Any]]:
        """列出用户情绪状态，按最近互动倒序，供面板表格使用。

        Args:
            persona_id: 人格标识。
            limit: 最多返回条数。

        Returns:
            用户情绪字典列表；组件不可用时返回空列表。
        """
        if not self._is_available or self._storage is None:
            return []
        try:
            users = self._storage.list_users(persona_id)
        except Exception as exc:
            logger.warning(f"读取用户情绪列表失败：{exc}")
            return []

        users.sort(key=lambda u: u.last_interaction, reverse=True)
        limit = max(1, min(int(limit or 200), 1000))

        rows: List[Dict[str, Any]] = []
        for user in users[:limit]:
            try:
                desc = tables.get_emotion_description(
                    user.affection,
                    user.current_libido,
                    user.current_aggression,
                    user.current_libido,
                    user.current_aggression,
                )
                label = desc.get("towards_user", "")
            except Exception:
                label = ""
            row = user.to_dict()
            row["towards_user"] = label
            rows.append(row)
        return rows

    def available_personas(self) -> List[str]:
        """列出存在情绪数据的 persona，供面板筛选。"""
        if self._storage is None:
            return []
        try:
            return self._storage.list_personas()
        except Exception:
            return []

    # ------------------------------------------------------------------
    # 内部
    # ------------------------------------------------------------------

    def _build_emotion_text(
        self,
        desc: Dict[str, Any],
        user: UserEmotionState,
        self_state: SelfState,
    ) -> str:
        """把情绪描述格式化成注入文本。

        格式沿用原实现的「混合标签 + 插值区间 + 数值面板」，
        末尾明确要求模型**不要提及数值**，避免把内部状态说给用户。
        """
        towards_info = desc.get("towards_info", {}) or {}
        towards = f"对你（{desc.get('towards_user', '')}）"
        if "labels" in towards_info:
            towards += f" [{towards_info['labels']}]"
        if "lib_range" in towards_info:
            towards += (
                f" (他力区间:{towards_info['lib_range']}"
                f"/他攻区间:{towards_info.get('agg_range', '')})"
            )

        self_info = desc.get("self_info", {}) or {}
        self_text = f"自身状态（{desc.get('self_state', '')}）"
        if "labels" in self_info:
            self_text += f" [{self_info['labels']}]"
        if "lib_range" in self_info:
            self_text += (
                f" (自力区间:{self_info['lib_range']}"
                f"/自攻区间:{self_info.get('agg_range', '')})"
            )

        def sign(value: float) -> str:
            return "↑" if value > 0.1 else ("↓" if value < -0.1 else "→")

        lib_o = desc.get("libido_other", 0.0) - user.base_libido
        agg_o = desc.get("aggression_other", 0.0) - user.base_aggression
        lib_s = desc.get("libido_self", 0.0) - self_state.base_libido
        agg_s = desc.get("aggression_self", 0.0) - self_state.base_aggression

        return (
            "【当前情绪状态】\n"
            f"{towards}\n"
            f"{self_text}\n"
            "【数值参考】"
            f"好感 {desc.get('affection', 0.0):.1f}/100 | "
            f"他力比多 {desc.get('libido_other', 0.0):.1f} "
            f"基线{user.base_libido:.1f}({sign(lib_o)}{abs(lib_o):.1f}) / "
            f"他攻击性 {desc.get('aggression_other', 0.0):.1f} "
            f"基线{user.base_aggression:.1f}({sign(agg_o)}{abs(agg_o):.1f}) | "
            f"自力比多 {desc.get('libido_self', 0.0):.1f} "
            f"基线{self_state.base_libido:.1f}({sign(lib_s)}{abs(lib_s):.1f}) / "
            f"自攻击性 {desc.get('aggression_self', 0.0):.1f} "
            f"基线{self_state.base_aggression:.1f}({sign(agg_s)}{abs(agg_s):.1f})\n"
            "请根据上述状态演绎角色，不要提及任何数值。"
        )

    def _inject_enabled(self) -> bool:
        if self._config is None:
            return True
        return bool(self._config.get("emotion.inject", True))

    def _initial_drive(self) -> float:
        if self._config is None:
            return DEFAULT_DRIVE
        try:
            return float(self._config.get("emotion.initial_drive", DEFAULT_DRIVE))
        except (TypeError, ValueError):
            return DEFAULT_DRIVE

    def _initial_affection(self) -> float:
        """新用户的初始好感度。

        好感度已收归情绪中枢统一管理（画像侧不再演化 favorability）。
        新用户仍以配置的 ``emotion.initial_affection`` 起步；已有用户由
        ``_seed_affection_from_profile`` 从画像的历史值一次性迁移过来。
        """
        if self._config is None:
            return DEFAULT_AFFECTION
        try:
            return float(
                self._config.get("emotion.initial_affection", DEFAULT_AFFECTION)
            )
        except (TypeError, ValueError):
            return DEFAULT_AFFECTION

    async def _seed_affection_from_profile(self, user_id: str, persona_id: str) -> None:
        """首次见到该用户时，用画像里的 favorability 作为好感度起点。

        合并前的历史数据里，好感度在画像（``profile.favorability``）和情绪
        中枢（``emotion.affection``）各存了一份。收归情绪中枢后，老用户的
        画像值需要迁移一次，否则会被重置成 ``initial_affection``。

        只在该用户尚无情绪记录时执行，迁移后由情绪中枢独占演化。

        Args:
            user_id: 已归一化的用户标识。
            persona_id: 人格标识。
        """
        try:
            from ..config import get_config

            config = get_config()
            if not bool(config.get("profile.favorability_owned_by_emotion", True)):
                return
            from ..core import get_component_manager
            from ..profile.storage import ProfileStorage

            manager = get_component_manager()
            profile_storage = manager.get_component("profile", ProfileStorage)
            if not profile_storage or not getattr(profile_storage, "is_available", False):
                return
            profile = await profile_storage.get_or_create(user_id, "", persona_id)
            value = float(getattr(profile, "favorability", 0.0) or 0.0)
            if value <= 0:
                return
            user = self.get_user_state(user_id, persona_id)
            user.affection = clamp(value, AFFECTION_MIN, AFFECTION_MAX)
            logger.info(
                f"好感度从画像迁移到情绪中枢：user={user_id} value={value:.2f}"
            )
        except Exception as exc:
            logger.debug(f"好感度迁移跳过：{exc}")

    @staticmethod
    def _get_llm_manager() -> Any:
        """取 LLMManager 组件（不可用返回 None）。"""
        try:
            from ..core import get_component_manager

            manager = get_component_manager()
            llm_manager = manager.get_component("llm_manager")
            if llm_manager and getattr(llm_manager, "is_available", False):
                return llm_manager
        except Exception as exc:
            logger.debug(f"获取 LLMManager 失败：{exc}")
        return None
