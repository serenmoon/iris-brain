"""用户身份映射测试"""

from unittest.mock import AsyncMock, MagicMock, Mock, patch

import pytest

from astrbot_plugin_iris_memory.iris_memory.identity import (
    parse_user_id_aliases,
    resolve_user_id,
)
from astrbot_plugin_iris_memory.iris_memory.platform.generic import GenericAdapter
from astrbot_plugin_iris_memory.iris_memory.profile.models import (
    UserProfile,
    profile_to_dict,
)
from astrbot_plugin_iris_memory.iris_memory.profile.storage import ProfileStorage

CONFIG = "astrbot_plugin_iris_memory.iris_memory.config.get_config"
STORAGE_CONFIG = "astrbot_plugin_iris_memory.iris_memory.profile.storage.get_config"


def _config(aliases) -> Mock:
    config = Mock()
    config.get = Mock(
        side_effect=lambda key, default=None: {"identity.user_id_aliases": aliases}.get(
            key, default
        )
    )
    return config


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("", {}),
        ("   ", {}),
        ("not json", {}),
        ("[1, 2]", {}),
        ('{"admin": "123"}', {"admin": "123"}),
        ('{" admin ": " 123 ", "": "x", "y": ""}', {"admin": "123"}),
        ({"admin": 123}, {"admin": "123"}),
        (None, {}),
    ],
)
def test_parse_user_id_aliases(raw, expected):
    assert parse_user_id_aliases(raw) == expected


def test_resolve_user_id_maps_only_listed_ids():
    with patch(CONFIG, return_value=_config('{"admin": "123"}')):
        assert resolve_user_id("admin") == "123"
        assert resolve_user_id("someone") == "someone"


def test_resolve_user_id_before_config_initialized():
    with patch(CONFIG, side_effect=RuntimeError("not initialized")):
        assert resolve_user_id("admin") == "admin"


# ======================================================================
# 方向自检（4.01.1）
#
# 别名语义是 {源: 目标}。方向写反时两个方向在语法上都合法，类型检查抓不到，
# 后果却是真实平台 ID 被归一成昵称、检索走进空桶、历史数据「看不见」。
# 因此在解析时做一次启发式告警：源像平台 ID 而目标不像 → 很可能写反了。
# ======================================================================


class TestDirectionSelfCheck:
    def test_reversed_direction_warns(self, caplog):
        """真实事故形态：数字 ID 被映射成昵称"""
        with caplog.at_level("WARNING"):
            aliases = parse_user_id_aliases('{"8495766039": "柠 夏"}')
        assert aliases == {"8495766039": "柠 夏"}  # 不自动纠正，只告警
        assert any("方向可能写反" in r.message for r in caplog.records), (
            "方向写反时没有告警，管理员无法察觉"
        )

    def test_correct_direction_does_not_warn(self, caplog):
        """正确方向：昵称 → 数字 ID，不应告警"""
        with caplog.at_level("WARNING"):
            aliases = parse_user_id_aliases('{"柠 夏": "8495766039"}')
        assert aliases == {"柠 夏": "8495766039"}
        assert not any("方向可能写反" in r.message for r in caplog.records)

    def test_id_to_id_does_not_warn(self, caplog):
        """两个都是平台 ID 时无法判断方向，不应误报"""
        with caplog.at_level("WARNING"):
            parse_user_id_aliases('{"10001": "10002"}')
        assert not any("方向可能写反" in r.message for r in caplog.records)

    def test_nickname_to_nickname_does_not_warn(self, caplog):
        """两个都不像平台 ID 时不应误报"""
        with caplog.at_level("WARNING"):
            parse_user_id_aliases('{"老王": "王哥"}')
        assert not any("方向可能写反" in r.message for r in caplog.records)

    def test_dict_form_also_checks_direction(self, caplog):
        """配置以 dict 形式给出时同样要自检"""
        with caplog.at_level("WARNING"):
            parse_user_id_aliases({"8495766039": "柠 夏"})
        assert any("方向可能写反" in r.message for r in caplog.records)

    def test_cache_key_is_raw_text_so_fix_takes_effect(self):
        """改好配置后必须立即生效，不能被缓存粘住"""
        # 第一次：写反
        parse_user_id_aliases('{"8495766039": "柠 夏"}')
        # 第二次：改对（不同文本 → 不同缓存键）
        fixed = parse_user_id_aliases('{"柠 夏": "8495766039"}')
        assert fixed == {"柠 夏": "8495766039"}
        # 旧配置仍按旧结果返回（缓存各自独立）
        old = parse_user_id_aliases('{"8495766039": "柠 夏"}')
        assert old == {"8495766039": "柠 夏"}


def test_generic_adapter_applies_alias():
    event = Mock()
    event.message_obj.sender.user_id = "admin"

    with patch(CONFIG, return_value=_config('{"admin": "123"}')):
        assert GenericAdapter().get_user_id(event) == "123"


class MemoryKV:
    def __init__(self, data: dict):
        self.data = dict(data)
        self.get_kv_data = AsyncMock(side_effect=self._get)
        self.put_kv_data = AsyncMock(side_effect=self._put)
        self.delete_kv_data = AsyncMock(side_effect=self._delete)

    async def _get(self, key, default=None):
        return self.data.get(key, default)

    async def _put(self, key, value):
        self.data[key] = value

    async def _delete(self, key):
        self.data.pop(key, None)


def _storage(data: dict) -> tuple[ProfileStorage, MemoryKV]:
    kv = MemoryKV(data)
    storage = ProfileStorage(MagicMock())
    storage._storage = kv
    storage._is_available = True
    return storage, kv


def _profile(user_id: str, **fields) -> dict:
    data = profile_to_dict(UserProfile(user_id=user_id))
    data.update(fields)
    return data


@pytest.mark.asyncio
async def test_alias_migration_merges_into_target():
    source = _profile("admin", occupation="工程师")
    storage, kv = _storage(
        {
            "user_index:default:default": ["admin", "123"],
            "user_profile:default:default:admin": source,
            "user_profile:default:default:123": _profile("123", interests=["a"]),
        }
    )

    with patch(STORAGE_CONFIG, return_value=_config('{"admin": "123"}')):
        assert await storage.migrate_alias_profiles() == 1
        assert await storage.migrate_alias_profiles() == 0

    merged = kv.data["user_profile:default:default:123"]
    assert merged["user_id"] == "123"
    assert merged["occupation"] == "工程师"
    assert merged["interests"] == ["a"]
    assert kv.data["user_index:default:default"] == ["123"]
    assert "user_profile:default:default:admin" not in kv.data
    assert kv.data["user_profile_backup:default:default:admin"] == source


@pytest.mark.asyncio
async def test_alias_migration_creates_missing_target():
    storage, kv = _storage(
        {
            "user_index:default:default": ["admin"],
            "user_profile:default:default:admin": _profile("admin", occupation="x"),
        }
    )

    with patch(STORAGE_CONFIG, return_value=_config('{"admin": "123"}')):
        await storage.migrate_alias_profiles()

    assert kv.data["user_profile:default:default:123"]["user_id"] == "123"
    assert kv.data["user_index:default:default"] == ["123"]


@pytest.mark.asyncio
async def test_no_aliases_leaves_data_untouched():
    data = {"user_index:default:default": ["admin"]}
    storage, kv = _storage(data)

    with patch(STORAGE_CONFIG, return_value=_config("")):
        assert await storage.migrate_alias_profiles() == 0

    assert kv.data == data
