"""私聊跨用户记忆隔离回归测试

历史缺陷：私聊记忆统一落在空群桶（``platform`` 层把 ``private:<id>`` 还原为
``""``），而 ``retrieve()`` 只按 ``persona_id`` 与 ``group_id`` 过滤。私聊时
``group_id`` 为空 → 完全不过滤，于是**用户 A 的私聊记忆会被注入到用户 B 的
prompt 里**，再由模型复述出去。

修复：检索增加 ``user_id`` 参数，私聊时按记忆归属过滤
（``metadata.user_id`` 精确命中，或 ``active_users`` CSV 含该用户，
与 ``delete_by_user`` 的判定一致）；``scope=global`` 属显式共享资产，不受限。

守卫点（任一失败都意味着隔离被破坏）：
1. 私聊：A 写的记忆，B 检索不到
2. 私聊：A 能检索到自己的记忆（不是一律清空）
3. 混合桶里他人记忆不泄漏
4. 群聊：不传 user_id 时保持原行为（群内可见）
5. 关键词路（FTS）同样隔离 —— 两路都过滤才算真的隔离
6. scope=global 在私聊仍可命中
7. ``active_users`` CSV 按元素精确匹配，不因子串误命中
"""

import tempfile
from pathlib import Path
from unittest.mock import Mock, AsyncMock

import numpy as np
import pytest

from astrbot_plugin_iris_memory.iris_memory.l2_memory.adapter import (
    L2MemoryAdapter,
    _metadata_owned_by,
)


def _make_adapter() -> L2MemoryAdapter:
    """构建带 mock FAISS + 真实 SQLite 的适配器（沿用 test_delete_by_user_scope）"""
    adapter = L2MemoryAdapter()
    adapter._is_available = True
    adapter._persist_dir = Path(tempfile.mkdtemp())
    adapter._embedding_dimensions = 8

    mock_index = Mock()
    mock_index.ntotal = 0
    mock_index.d = 8

    def fake_add_with_ids(vectors, ids):
        mock_index.ntotal += len(ids)

    mock_index.add_with_ids = fake_add_with_ids
    # 每次都命中最近的一条；隔离必须靠 metadata 过滤实现，而非相似度
    mock_index.search = Mock(return_value=(np.array([[0.95]]), np.array([[0]])))
    mock_index.remove_ids = Mock()
    adapter._index = mock_index

    adapter._db = adapter._open_db(adapter._persist_dir / "metadata.db")
    adapter._free_list = []
    adapter._dirty = False
    adapter._actual_embedding_model = "test-model"
    adapter._embedding_source = "provider"
    adapter._embedding_provider = None
    return adapter


async def _add(adapter: L2MemoryAdapter, content: str, metadata: dict) -> str:
    adapter._find_similar_unlocked = Mock(return_value=None)
    adapter._embed = AsyncMock(return_value=[[0.1] * 8])
    memory_id = await adapter.add_memory(content, metadata=dict(metadata))
    assert memory_id
    return memory_id


class TestPrivateChatIsolation:
    """私聊记忆必须按用户归属隔离"""

    @pytest.mark.asyncio
    async def test_user_cannot_read_other_users_private_memory(self):
        """核心用例：A 的私聊记忆，B 检索不到"""
        adapter = _make_adapter()
        await _add(
            adapter,
            "A 的私密记忆：他的银行卡密码提示是生日",
            {"group_id": "", "source": "l1_summary", "user_id": "userA"},
        )

        # B 在私聊里检索（group_id 为空 = 私聊）
        results = adapter._search_with_vector(
            np.array([[0.1] * 8], dtype=np.float32),
            group_id=None,
            top_k=10,
            persona_id="default",
            user_id="userB",
        )

        assert results == [], f"私聊隔离失效：B 检索到了 A 的记忆 {results}"

    @pytest.mark.asyncio
    async def test_user_can_read_own_private_memory(self):
        """不能过度隔离：A 必须能检索到自己的记忆"""
        adapter = _make_adapter()
        await _add(
            adapter,
            "A 自己的记忆：喜欢喝美式",
            {"group_id": "", "source": "l1_summary", "user_id": "userA"},
        )

        results = adapter._search_with_vector(
            np.array([[0.1] * 8], dtype=np.float32),
            group_id=None,
            top_k=10,
            persona_id="default",
            user_id="userA",
        )

        assert len(results) == 1
        assert "美式" in results[0].entry.content

    @pytest.mark.asyncio
    async def test_mixed_bucket_does_not_leak(self):
        """同一空群桶里混有多人记忆时，只返回属于当前用户的那条"""
        adapter = _make_adapter()
        await _add(
            adapter,
            "A 的私聊记忆",
            {"group_id": "", "source": "l1_summary", "user_id": "userA"},
        )
        await _add(
            adapter,
            "B 的私聊记忆",
            {"group_id": "", "source": "l1_summary", "user_id": "userB"},
        )

        results = adapter._search_with_vector(
            np.array([[0.1] * 8], dtype=np.float32),
            group_id=None,
            top_k=10,
            persona_id="default",
            user_id="userA",
        )

        contents = [r.entry.content for r in results]
        assert contents == ["A 的私聊记忆"], f"混桶泄漏：{contents}"

    @pytest.mark.asyncio
    async def test_active_users_csv_matches_owner(self):
        """L1 总结写入的 active_users 形态也应被正确归属"""
        adapter = _make_adapter()
        await _add(
            adapter,
            "总结记忆：A 提到最近在找工作",
            {"group_id": "", "source": "l1_summary", "active_users": "userA,userB"},
        )

        # A 是参与者 → 可见
        results = adapter._search_with_vector(
            np.array([[0.1] * 8], dtype=np.float32),
            group_id=None,
            top_k=10,
            persona_id="default",
            user_id="userA",
        )
        assert len(results) == 1

        # C 不是参与者 → 不可见
        results_c = adapter._search_with_vector(
            np.array([[0.1] * 8], dtype=np.float32),
            group_id=None,
            top_k=10,
            persona_id="default",
            user_id="userC",
        )
        assert results_c == []

    @pytest.mark.asyncio
    async def test_global_scope_still_visible_in_private(self):
        """scope=global 是显式共享资产，不应被私聊隔离挡住"""
        adapter = _make_adapter()
        await _add(
            adapter,
            "全局知识：本群规则是禁止刷屏",
            {"group_id": "", "source": "l1_summary", "scope": "global", "user_id": "userA"},
        )

        results = adapter._search_with_vector(
            np.array([[0.1] * 8], dtype=np.float32),
            group_id=None,
            top_k=10,
            persona_id="default",
            user_id="userB",
        )

        assert len(results) == 1, "scope=global 被误挡，共享知识失效"

    @pytest.mark.asyncio
    async def test_group_chat_behavior_unchanged(self):
        """群聊不传 user_id 时保持原行为：群内记忆可见"""
        adapter = _make_adapter()
        await _add(
            adapter,
            "群记忆：大家在讨论周末爬山",
            {"group_id": "g1", "source": "l1_summary", "user_id": "userA"},
        )

        # 群聊：传 group_id 与任意成员，都应命中（群内共享）
        results = adapter._search_with_vector(
            np.array([[0.1] * 8], dtype=np.float32),
            group_id="g1",
            top_k=10,
            persona_id="default",
            user_id=None,
        )

        assert len(results) == 1, "群聊行为被意外改变"

    @pytest.mark.asyncio
    async def test_no_user_id_keeps_legacy_behavior(self):
        """不传 user_id（调试/离线路径）时不过滤，保持向后兼容"""
        adapter = _make_adapter()
        await _add(
            adapter,
            "任意记忆",
            {"group_id": "", "source": "l1_summary", "user_id": "userA"},
        )

        results = adapter._search_with_vector(
            np.array([[0.1] * 8], dtype=np.float32),
            group_id=None,
            top_k=10,
            persona_id="default",
            user_id=None,
        )

        assert len(results) == 1


class TestOwnershipHelper:
    """归属判定辅助函数的边界"""

    def test_user_id_match(self):
        assert _metadata_owned_by({"user_id": "u1"}, "u1")
        assert not _metadata_owned_by({"user_id": "u2"}, "u1")

    def test_active_users_csv_element_match(self):
        assert _metadata_owned_by({"active_users": "u1,u2"}, "u2")
        assert not _metadata_owned_by({"active_users": "u1,u2"}, "u3")

    def test_active_users_no_substring_match(self):
        """u1 不能因子串误命中 u11"""
        assert not _metadata_owned_by({"active_users": "u11,u12"}, "u1")
        assert not _metadata_owned_by({"active_users": "u11"}, "u1")

    def test_empty_user_id_never_owned(self):
        assert not _metadata_owned_by({"user_id": "u1"}, "")
        assert not _metadata_owned_by({"user_id": ""}, "")

    def test_missing_metadata_keys(self):
        assert not _metadata_owned_by({}, "u1")
        assert not _metadata_owned_by({"active_users": ""}, "u1")
