"""情绪状态的持久化。

与 `middcom/astrbot_plugin_affection` 的 JSON 文件方案不同，这里用 SQLite：

- 与 `l2_memory` / `l3_kg` / `learning` / `persona_evolution` 保持一致的存储形态；
- 支持按 `user_id` / `persona_id` 精确查询与删除（用户级清除时不会漏删）；
- 单文件 + WAL，崩溃后不易半写。

表结构：

- ``emotion_self``：机器人自身双驱，按 persona 隔离；
- ``emotion_user``：机器人对某用户的双驱与好感度，``(user_id, persona_id)`` 唯一。
"""

import sqlite3
from pathlib import Path
from typing import List, Optional

from ..core import get_logger
from .models import SelfState, UserEmotionState

logger = get_logger("emotion.storage")

_SCHEMA_VERSION = 1

_SCHEMA = """
CREATE TABLE IF NOT EXISTS emotion_self (
    persona_id TEXT PRIMARY KEY,
    base_libido REAL NOT NULL DEFAULT 25.0,
    base_aggression REAL NOT NULL DEFAULT 25.0,
    current_libido REAL NOT NULL DEFAULT 25.0,
    current_aggression REAL NOT NULL DEFAULT 25.0,
    last_update REAL NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS emotion_user (
    user_id TEXT NOT NULL,
    persona_id TEXT NOT NULL DEFAULT 'default',
    base_libido REAL NOT NULL DEFAULT 25.0,
    base_aggression REAL NOT NULL DEFAULT 25.0,
    current_libido REAL NOT NULL DEFAULT 25.0,
    current_aggression REAL NOT NULL DEFAULT 25.0,
    affection REAL NOT NULL DEFAULT 50.0,
    turn_count INTEGER NOT NULL DEFAULT 0,
    last_interaction REAL NOT NULL DEFAULT 0,
    last_update REAL NOT NULL DEFAULT 0,
    idle_triggered INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (user_id, persona_id)
);

CREATE INDEX IF NOT EXISTS idx_emotion_user_last
    ON emotion_user(last_interaction);
CREATE INDEX IF NOT EXISTS idx_emotion_user_persona
    ON emotion_user(persona_id);
"""


class EmotionStorage:
    """情绪状态的 SQLite 存储。

    Args:
        db_path: 数据库文件路径。
    """

    def __init__(self, db_path: Path):
        self._db_path = Path(db_path)
        self._db: Optional[sqlite3.Connection] = None

    # ------------------------------------------------------------------
    # 生命周期
    # ------------------------------------------------------------------

    def init_schema(self) -> None:
        """建表并设置 schema 版本。"""
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(str(self._db_path), check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA foreign_keys=ON")
        self._db.execute("PRAGMA busy_timeout=5000")
        self._db.executescript(_SCHEMA)
        self._db.execute(f"PRAGMA user_version={_SCHEMA_VERSION}")
        self._db.commit()

    def close(self) -> None:
        """关闭数据库连接。"""
        if self._db is not None:
            try:
                self._db.commit()
            except Exception:
                pass
            try:
                self._db.close()
            except Exception:
                pass
            self._db = None

    # ------------------------------------------------------------------
    # 自身状态
    # ------------------------------------------------------------------

    def get_self(self, persona_id: str = "default") -> SelfState:
        """读取机器人自身状态，不存在时返回默认值（不写库）。"""
        if self._db is None:
            return SelfState()
        row = self._db.execute(
            "SELECT * FROM emotion_self WHERE persona_id = ?", (persona_id,)
        ).fetchone()
        if row is None:
            return SelfState()
        return SelfState(
            base_libido=row["base_libido"],
            base_aggression=row["base_aggression"],
            current_libido=row["current_libido"],
            current_aggression=row["current_aggression"],
            last_update=row["last_update"],
        )

    def save_self(self, state: SelfState, persona_id: str = "default") -> None:
        """写入机器人自身状态（upsert）。"""
        if self._db is None:
            return
        self._db.execute(
            """
            INSERT INTO emotion_self
                (persona_id, base_libido, base_aggression,
                 current_libido, current_aggression, last_update)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(persona_id) DO UPDATE SET
                base_libido = excluded.base_libido,
                base_aggression = excluded.base_aggression,
                current_libido = excluded.current_libido,
                current_aggression = excluded.current_aggression,
                last_update = excluded.last_update
            """,
            (
                persona_id,
                state.base_libido,
                state.base_aggression,
                state.current_libido,
                state.current_aggression,
                state.last_update,
            ),
        )
        self._db.commit()

    # ------------------------------------------------------------------
    # 用户状态
    # ------------------------------------------------------------------

    def get_user(self, user_id: str, persona_id: str = "default") -> Optional[
        UserEmotionState
    ]:
        """读取某用户的情绪状态，不存在返回 None。"""
        if self._db is None:
            return None
        row = self._db.execute(
            "SELECT * FROM emotion_user WHERE user_id = ? AND persona_id = ?",
            (user_id, persona_id),
        ).fetchone()
        return _row_to_user(row) if row is not None else None

    def upsert_user(self, state: UserEmotionState) -> None:
        """写入某用户的情绪状态（upsert）。"""
        if self._db is None:
            return
        self._db.execute(
            """
            INSERT INTO emotion_user
                (user_id, persona_id, base_libido, base_aggression,
                 current_libido, current_aggression, affection, turn_count,
                 last_interaction, last_update, idle_triggered)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id, persona_id) DO UPDATE SET
                base_libido = excluded.base_libido,
                base_aggression = excluded.base_aggression,
                current_libido = excluded.current_libido,
                current_aggression = excluded.current_aggression,
                affection = excluded.affection,
                turn_count = excluded.turn_count,
                last_interaction = excluded.last_interaction,
                last_update = excluded.last_update,
                idle_triggered = excluded.idle_triggered
            """,
            (
                state.user_id,
                state.persona_id,
                state.base_libido,
                state.base_aggression,
                state.current_libido,
                state.current_aggression,
                state.affection,
                state.turn_count,
                state.last_interaction,
                state.last_update,
                1 if state.idle_triggered else 0,
            ),
        )
        self._db.commit()

    def list_users(self, persona_id: str = "default") -> List[UserEmotionState]:
        """列出某 persona 下全部用户状态。"""
        if self._db is None:
            return []
        rows = self._db.execute(
            "SELECT * FROM emotion_user WHERE persona_id = ?",
            (persona_id,),
        ).fetchall()
        return [_row_to_user(r) for r in rows]

    def list_personas(self) -> List[str]:
        """列出所有存在情绪数据的 persona_id，用于周期衰减遍历。"""
        if self._db is None:
            return []
        rows = self._db.execute(
            "SELECT persona_id FROM emotion_user GROUP BY persona_id"
        ).fetchall()
        ids = {r["persona_id"] for r in rows}
        self_rows = self._db.execute(
            "SELECT persona_id FROM emotion_self GROUP BY persona_id"
        ).fetchall()
        ids |= {r["persona_id"] for r in self_rows}
        return sorted(ids) if ids else ["default"]

    def delete_user(self, user_id: str, persona_id: Optional[str] = None) -> int:
        """删除某用户的情绪状态。

        Args:
            user_id: 用户标识。
            persona_id: 指定 persona 时只删该人格；None 表示删全部人格。

        Returns:
            删除的行数。
        """
        if self._db is None:
            return 0
        if persona_id is None:
            cur = self._db.execute(
                "DELETE FROM emotion_user WHERE user_id = ?", (user_id,)
            )
        else:
            cur = self._db.execute(
                "DELETE FROM emotion_user WHERE user_id = ? AND persona_id = ?",
                (user_id, persona_id),
            )
        self._db.commit()
        return cur.rowcount or 0


def _row_to_user(row: sqlite3.Row) -> UserEmotionState:
    """把数据库行转成数据模型。"""
    return UserEmotionState(
        user_id=row["user_id"],
        persona_id=row["persona_id"],
        base_libido=row["base_libido"],
        base_aggression=row["base_aggression"],
        current_libido=row["current_libido"],
        current_aggression=row["current_aggression"],
        affection=row["affection"],
        turn_count=row["turn_count"],
        last_interaction=row["last_interaction"],
        last_update=row["last_update"],
        idle_triggered=bool(row["idle_triggered"]),
    )
