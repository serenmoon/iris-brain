"""Fork 自有功能的守卫测试。

这些断言不依赖 AstrBot 运行时，只检查仓库里的关键实现是否还在。
每次同步上游后运行；任何一项失败都说明 Fork 的自有功能被覆盖了。
"""

from pathlib import Path

import re

ROOT = Path(__file__).resolve().parents[2]

REQUEST_HOOK = "iris_memory/core/llm_request_hook.py"
RESPONSE_HOOK = "iris_memory/core/llm_response_hook.py"
METADATA = "metadata.yaml"
FORK_REPO = "github.com/serenmoon/iris-brain"


def _read(relative_path: str) -> str:
    return (ROOT / relative_path).read_text(encoding="utf-8-sig")


def _function_body(source: str, marker: str) -> str:
    """返回顶层函数从 marker 到下一个顶层 def 之间的源码。"""
    start = source.index(marker) + len(marker)
    rest = source[start:]
    endings = [rest.find("\n\nasync def "), rest.find("\n\ndef ")]
    valid = [index for index in endings if index != -1]
    return rest[: min(valid)] if valid else rest


def test_shared_request_budget_is_wired():
    source = _read(REQUEST_HOOK)
    assert "def _apply_request_budget(" in source, "统一上下文预算函数被删除了"
    preprocess = _function_body(source, "async def preprocess_llm_request(")
    assert "_apply_request_budget(" in preprocess, "统一上下文预算没有在请求预处理里调用"


def test_image_backfill_is_wired():
    source = _read(REQUEST_HOOK)
    assert "async def _build_image_map(" in source, "图片描述映射函数被删除了"
    assert "def _get_inline_image_desc(" in source, "行内图片描述函数被删除了"
    l1_collect = _function_body(source, "async def _collect_l1_context(")
    assert "_build_image_map(" in l1_collect, "图片描述映射没有接回 L1 上下文收集"
    assert "_get_inline_image_desc(" in l1_collect, "L1 上下文没有使用行内图片描述"


def test_current_turn_image_context_is_wired():
    source = _read(REQUEST_HOOK)
    assert (
        "async def _collect_current_turn_image_context(" in source
    ), "本轮图片上下文函数被删除了"
    preprocess = _function_body(source, "async def preprocess_llm_request(")
    assert (
        "_collect_current_turn_image_context(" in preprocess
    ), "本轮图片上下文没有接入请求预处理"


def test_image_memory_is_wired():
    bridge = _read("iris_memory/image/memory_bridge.py")
    assert "async def store_image_memory(" in bridge, "图片记忆写入函数被删除了"
    assert "store_image_memory(" in _read(REQUEST_HOOK), "related 模式没有写入图片记忆"
    assert "store_image_memory(" in _read("iris_memory/core/message_hook.py"), (
        "all 模式没有写入图片记忆"
    )


def test_image_memory_dedupe_and_retention():
    source = _read("iris_memory/image/memory_bridge.py")
    assert "find_memory_id_by_metadata" in source, "图片记忆的精确去重查询被删除了"
    assert "session_id=session_id" in source, "图片记忆去重没有限定会话"
    assert "skip_dedup=True" in source, "图片记忆写入没有关闭语义去重"
    assert "expires_at" in source, "图片记忆的 TTL 过期时间被删除了"


def test_telegram_temp_files_are_cleaned():
    source = _read("iris_memory/core/message_hook.py")
    assert "_remove_prepared_image_file" in source, "下载临时文件的清理逻辑被删除了"


def test_image_memory_is_scoped_to_chat():
    source = _read("iris_memory/image/memory_bridge.py")
    assert '"group_id": group_id' in source, "图片记忆没有记录群 ID"
    tool = _read("iris_memory/tools/recent_images.py")
    assert "session_id" in tool, "最近图片工具没有按会话过滤"
    assert "_normalize_days(" in tool, "days 参数没有做范围收敛"


def test_telegram_adapter_is_registered():
    factory = _read("iris_memory/platform/factory.py")
    assert "TelegramAdapter" in factory, "Telegram 适配器没有注册"
    assert '"telegram"' in factory, "Telegram 平台键被删除了"
    adapter = _read("iris_memory/platform/telegram.py")
    assert "async def prepare_images(" in adapter, "Telegram 图片下载入口被删除了"


def test_platform_prepare_images_is_wired():
    assert "async def prepare_images(" in _read("iris_memory/platform/base.py")
    assert "prepare_images(" in _read("iris_memory/core/message_hook.py"), (
        "图片入队没有调用平台图片预处理"
    )
    assert "image_info_has_source" in _read("iris_memory/core/llm_request_hook.py"), (
        "图片解析没有接受本地文件来源"
    )


def test_error_friendly_stays_strict():
    source = _read("iris_memory/extras/error_friendly.py")
    assert "LLM_ERROR_MESSAGE_EXTRA_KEY" in source, "框架错误标记检测被删除了"
    assert "ERROR_PREFIXES" in source, "框架错误前缀匹配被删除了"
    assert "has_framework_indicator" not in source, "宽松的错误启发式又回来了"


def test_recent_images_tool_registered():
    registry = _read("iris_memory/tools/registry.py")
    assert "GetRecentImagesTool" in registry, "最近图片工具没有注册"
    assert "get_recent_images" in registry, "最近图片工具名被删除了"
    assert "get_recent_images" in _read("iris_memory/tools/recent_images.py")


def test_summary_strips_image_placeholders():
    source = _read("iris_memory/l1_buffer/summarizer.py")
    assert "_clean_image_placeholders" in source, "摘要前的图片占位符清理被删除了"


def test_l1_dedupe_is_wired():
    source = _read(REQUEST_HOOK)
    assert "def _dedupe_l1_messages(" in source, "L1 重复回复去重函数被删除了"
    l1_collect = _function_body(source, "async def _collect_l1_context(")
    assert "_dedupe_l1_messages(messages)" in l1_collect, "L1 注入前没有做重复回复去重"


def test_response_dedupe_is_present():
    source = _read(RESPONSE_HOOK)
    assert "iris_l1_response_digest" in source, "同一事件重复响应的去重逻辑被删除了"


def test_metadata_points_to_this_fork():
    assert FORK_REPO in _read(METADATA), "metadata.yaml 的仓库地址被改回了上游"


def test_private_chat_collection_is_wired():
    collector = _read("iris_memory/persona_evolution/collector.py")
    assert "_private_session_key" in collector, "私聊语料会话键被删除了"
    assert "allow_private" in collector, "私聊采集开关被删除了"
    component = _read("iris_memory/persona_evolution/component.py")
    assert "persona_evolution.collect_private" in component, "私聊采集配置没有接线"


def test_private_job_switch_is_wired():
    storage = _read("iris_memory/persona_evolution/storage.py")
    assert "include_private" in storage, "任务级私聊开关（数据库列/范围过滤）被删除了"
    service = _read("iris_memory/persona_evolution/service.py")
    assert "include_private=job.include_private" in service, "抽样没有使用任务级私聊开关"
    routes = _read("iris_memory/web/routes/persona_evolution.py")
    assert '"include_private"' in routes, "任务接口没有暴露 include_private"


def test_metadata_version_uses_fork_scheme():
    metadata = _read(METADATA)
    match = re.search(r"^version:\s*(\S+)", metadata, re.MULTILINE)
    assert match, "metadata.yaml 缺少 version 字段"
    raw = match.group(1)
    version = raw.strip("\"'")
    assert raw[:1] in "\"'", (
        "version 必须加引号：YAML 会把 1.00 解析成浮点数 1.0，"
        "AstrBot 更新时校验「version 必须是非空字符串」会直接失败"
    )
    assert re.fullmatch(r"\d+\.\d{1,2}(\.\d+)?", version), (
        f"版本号 {version} 不符合 Fork 规则（三段式 X.YY.Z）："
        "大版本进 X，功能更新是 YY 两位（4.00.0 → 4.01.0），修复 +0.00.1"
    )
    assert not version.startswith("3."), "插件版本号不要沿用上游 3.x"
    assert version in _read("README.md"), "README 没有引用 metadata.yaml 里的当前版本号"


# ======================================================================
# 情绪中枢（1.1.0）
#
# 情绪横跨额叶（动机）与颞叶（情绪反应）。这些断言守住「接入链」的
# 四个环节，任何一环被后续改动删掉，情绪都会静默失效（不报错、只是
# 回复不再体现心境），因此必须由守卫兜住。
# ======================================================================


def test_emotion_module_exists():
    """情绪模块的六个部件必须在位。"""
    from pathlib import Path

    root = Path(__file__).resolve().parents[2] / "iris_memory" / "emotion"
    for name in (
        "__init__.py",
        "component.py",
        "models.py",
        "tables.py",
        "storage.py",
        "decay.py",
        "adjuster.py",
    ):
        assert (root / name).is_file(), f"情绪模块缺少 {name}"


def test_emotion_component_is_registered():
    """组件必须被 create_components 注册，否则永远不会实例化。"""
    lifecycle = _read("iris_memory/core/lifecycle.py")
    assert "EmotionComponent" in lifecycle, "情绪组件没有在 lifecycle 中被引用"
    assert 'config.get("emotion.enable")' in lifecycle, (
        "情绪组件注册没有按 emotion.enable 守卫"
    )


def test_emotion_injection_is_wired():
    """情绪必须进入注入链路，且排在 L1 之前。"""
    hook = _read("iris_memory/core/llm_request_hook.py")
    assert "async def _collect_emotion_context(" in hook, "情绪收集函数被删除了"
    preprocess = _function_body(hook, "async def preprocess_llm_request(")
    assert "_collect_emotion_context(" in preprocess, "情绪收集没有接入请求预处理"

    # 情绪段必须在注入函数里，且顺序在 l1_context 之前
    inject = _function_body(hook, "def _inject_to_extra_user_content_parts(")
    assert '("emotion", emotion_text)' in inject, "注入函数缺少 emotion 段"
    assert inject.index('("emotion"') < inject.index('("l1_context"'), (
        "情绪段应排在 L1 之前：它是解释后续内容的背景"
    )


def test_emotion_decay_is_scheduled():
    """衰减任务必须注册，否则情绪涨上去就回不来。"""
    lifecycle = _read("iris_memory/core/lifecycle.py")
    assert 'task_name="emotion_decay"' in lifecycle, "情绪衰减周期任务没有注册"
    assert "tick_decay" in lifecycle, "衰减任务没有接到 EmotionComponent.tick_decay"


def test_emotion_conflict_detection_is_wired():
    """必须提示与第三方情绪插件的冲突，否则模型会收到两套情绪信号。"""
    main_src = _read("main.py")
    assert "astrbot_plugin_affection" in main_src, (
        "缺少与 astrbot_plugin_affection 的冲突检测"
    )


def test_emotion_uses_direct_generation():
    """潜意识分析必须走 generate_direct。

    走 generate() 会触发 on_llm_request 钩子，情绪分析再次注入情绪，
    形成递归；同时 generate() 不透传 system_prompt。
    """
    adjuster = _read("iris_memory/emotion/adjuster.py")
    assert "generate_direct(" in adjuster, "潜意识分析没有使用 generate_direct"
    assert "self._llm.generate(" not in adjuster, (
        "潜意识分析不能用 generate()：会递归触发情绪注入"
    )


def test_brain_doc_covers_deep_structures():
    """脑区映射必须覆盖深部结构，否则「新增能力归哪个脑区」的判据不完整。"""
    brain = _read("BRAIN.md")
    for term in ("海马体", "杏仁体", "丘脑", "下丘脑"):
        assert term in brain, f"BRAIN.md 缺少「{term}」的结构映射"
    # 四大脑叶也要在
    for lobe in ("额叶", "顶叶", "颞叶", "枕叶"):
        assert lobe in brain, f"BRAIN.md 缺少「{lobe}」"


# ======================================================================
# 推断层自治（1.2.0）
#
# 目标是让 LLMManager 不认识宿主。这几条断言把它钉住：一旦有人为了方便
# 重新在 manager.py 里直接调 context.*，解耦就破了，而这类回归**不会报错**，
# 只会在宿主升级时集体失效。
# ======================================================================


def test_inference_backend_contract_exists():
    """协议与归一化结果必须在位。"""
    backend = _read("iris_memory/llm/backend.py")
    assert "class InferenceBackend" in backend, "InferenceBackend 协议被删除了"
    assert "class InferenceResult" in backend, "InferenceResult 被删除了"
    assert "def extract_usage(" in backend, "extract_usage 被删除了"
    # 协议必须自己不依赖宿主（只看真实 import 行，文档里提到不算）
    for line in backend.splitlines():
        bare = line.strip()
        assert not (
            bare.startswith("from astrbot") or bare.startswith("import astrbot")
        ), f"backend.py 不应依赖宿主：{bare}"


def test_llm_manager_has_no_host_import():
    """manager.py 不得再直接依赖宿主。

    这是解耦的核心验收项：无 astrbot import、无 self._context 调用。
    """
    manager = _read("iris_memory/llm/manager.py")
    for line in manager.splitlines():
        bare = line.strip()
        assert not (
            bare.startswith("from astrbot") or bare.startswith("import astrbot")
        ), f"manager.py 又出现了宿主 import，推断层解耦被破坏：{bare}"
    assert "self._context." not in manager, (
        "manager.py 又直接调用 self._context.*，应改为经 InferenceBackend"
    )


def test_astrbot_backend_is_isolated():
    """宿主接触面必须集中在 backends/astrbot.py。"""
    backend_impl = _read("iris_memory/llm/backends/astrbot.py")
    assert "class AstrBotInferenceBackend" in backend_impl, "AstrBot 后端实现被删除了"
    assert "llm_generate(" in backend_impl, "后端没有实现宿主钩子链路径"
    assert "text_chat(" in backend_impl, "后端没有实现直连 Provider 路径"


def test_llm_manager_accepts_custom_backend():
    """LLMManager 必须允许注入自定义后端，否则无法脱离宿主。"""
    manager = _read("iris_memory/llm/manager.py")
    assert "backend: Optional[\"InferenceBackend\"] = None" in manager, (
        "LLMManager.__init__ 没有 backend 注入参数"
    )
    assert "_require_backend" in manager, "缺少后端就绪检查"


# ======================================================================
# 知识层（1.3.0）
#
# 知识不属自有记忆，是外部参考资料。这里的断言守两件事：
# 一是「接进来了」（组件注册 + 注入链路），二是「坏了能看见」（探针）。
# 后者尤其重要——宿主 KB 有两处静默失败，没有探针就会安静地少一块知识。
# ======================================================================


def test_kb_module_exists():
    """知识模块的四个部件必须在位。"""
    from pathlib import Path

    root = Path(__file__).resolve().parents[2] / "iris_memory" / "kb"
    for name in ("__init__.py", "source.py", "astrbot_kb.py", "component.py"):
        assert (root / name).is_file(), f"知识模块缺少 {name}"


def test_kb_component_is_registered():
    """组件必须被 create_components 注册。"""
    lifecycle = _read("iris_memory/core/lifecycle.py")
    assert "KnowledgeComponent" in lifecycle, "知识组件没有在 lifecycle 中被引用"
    assert 'config.get("kb.enable")' in lifecycle, (
        "知识组件注册没有按 kb.enable 守卫"
    )


def test_kb_injection_is_wired():
    """知识必须进入注入链路，且排在 L3 之后、learning 之前。"""
    hook = _read("iris_memory/core/llm_request_hook.py")
    assert "async def _collect_kb_context(" in hook, "知识收集函数被删除了"
    preprocess = _function_body(hook, "async def preprocess_llm_request(")
    assert "_collect_kb_context(" in preprocess, "知识收集没有接入请求预处理"

    inject = _function_body(hook, "def _inject_to_extra_user_content_parts(")
    assert '("kb", kb_text)' in inject, "注入函数缺少 kb 段"
    # 内部记忆优先于外部知识
    assert inject.index('("l3_kg"') < inject.index('("kb"'), (
        "外部知识应排在 L3 之后：自己的记忆比文档更贴近对话"
    )
    assert inject.index('("kb"') < inject.index('("learning"'), (
        "外部知识应排在 learning 之前"
    )


def test_kb_probes_are_present():
    """三个探针必须都在，否则知识坏了无从发现。

    - 名字解析探针：区分「找不到」与「存在但坏」；
    - 返回形态探针：区分 None（无命中）与 {}（无可用库）；
    - 覆盖面探针：健康库无命中记入 partial_sources。
    """
    impl = _read("iris_memory/kb/astrbot_kb.py")
    assert "get_kb_by_name" in impl, "缺少名字解析探针"
    assert "init_error" in impl, "没有检查 KB 的初始化错误"
    assert "outcome.missing" in impl, "没有记录缺失的知识源"
    assert "outcome.broken" in impl, "没有记录损坏的知识源"
    assert "partial_sources" in impl, "没有记录覆盖面缺口"
    assert "failed = True" in impl, "检索异常没有标记 failed"

    src = _read("iris_memory/kb/source.py")
    assert "def degraded(" in src, "SearchOutcome 缺少 degraded"
    assert "def coverage_incomplete(" in src, "SearchOutcome 缺少 coverage_incomplete"
    assert "partial_sources" in src, "SearchOutcome 缺少 partial_sources 字段"


def test_kb_never_raises():
    """知识检索绝不能把异常抛给对话主链。"""
    impl = _read("iris_memory/kb/astrbot_kb.py")
    # 宿主的三类异常都要在内部消化
    assert "except ValueError" in impl, "没有捕获宿主的 ValueError"
    assert impl.count("except Exception") >= 2, (
        "捕获点不足：解析、检索、格式化都应各自兜底"
    )
    # 格式化层不能抛
    comp = _read("iris_memory/kb/component.py")
    assert "if not outcome.usable:" in comp, (
        "format_for_injection 没有在无证据时提前返回空串"
    )


def test_kb_is_budgeted():
    """外部知识必须参与预算裁剪，且无内容时不影响既有分配。"""
    hook = _read("iris_memory/core/llm_request_hook.py")
    budget = _function_body(hook, "def _apply_request_budget(")
    assert '("kb", kb_text' in budget, "知识段没有进入预算分配"
    assert "total_ratio > 1.0" in budget, (
        "缺少比例归一化：新增段后各段预算之和会超过总预算"
    )
    assert "if kb_text:" in budget, (
        "知识段应仅在非空时加入，否则会稀释其它段的预算"
    )


# ======================================================================
# 大脑状态面板（1.4.0）
#
# 面板是「可观测性」的载体：情绪、知识健康、推断后端如果只能看日志，
# 出问题时就没有顺手的第一现场。这几条断言守住三层接线：
# 后端路由 → 前端 API → 视图与导航。
# ======================================================================


def test_brain_routes_are_registered():
    """大脑状态的后端路由必须注册。"""
    from pathlib import Path

    route_file = (
        Path(__file__).resolve().parents[2]
        / "iris_memory"
        / "web"
        / "routes"
        / "brain.py"
    )
    assert route_file.is_file(), "缺少 brain.py 路由文件"

    body = _read("iris_memory/web/routes/brain.py")
    assert "/brain" in body, "路由前缀不是 /brain"
    for endpoint in ("/overview", "/emotion/users", "/emotion/reset", "/kb/probe"):
        assert endpoint in body, f"缺少接口 {endpoint}"

    web_init = _read("iris_memory/web/__init__.py")
    assert "register_brain_routes" in web_init, "路由没有在 web/__init__ 中注册"


def test_brain_frontend_is_wired():
    """前端 API、视图、路由、导航四处必须齐全。"""
    from pathlib import Path

    root = Path(__file__).resolve().parents[2] / "iris_memory" / "web" / "frontend"
    view = root / "src" / "views" / "BrainView.vue"
    api = root / "src" / "api" / "brain.ts"
    assert view.is_file(), "缺少 BrainView.vue"
    assert api.is_file(), "缺少 api/brain.ts"

    router = (root / "src" / "router" / "index.ts").read_text(encoding="utf-8")
    assert "BrainView.vue" in router, "路由表没有挂载 BrainView"
    assert "path: '/brain'" in router, "路由表缺少 /brain 路径"

    app = (root / "src" / "App.vue").read_text(encoding="utf-8")
    assert "'/brain'" in app, "左侧导航缺少「大脑状态」入口"

    api_index = (root / "src" / "api" / "index.ts").read_text(encoding="utf-8")
    assert "./brain" in api_index, "api/index.ts 没有导出 brain 模块"


def test_brain_view_covers_three_panels():
    """面板必须覆盖情绪、知识、推断三块，缺一块就等于「看不见」。"""
    from pathlib import Path

    view = (
        Path(__file__).resolve().parents[2]
        / "iris_memory"
        / "web"
        / "frontend"
        / "src"
        / "views"
        / "BrainView.vue"
    ).read_text(encoding="utf-8")

    for panel in ("情绪中枢", "知识层", "推断后端"):
        assert panel in view, f"面板缺少「{panel}」"


def test_brain_panel_exposes_health_not_just_counts():
    """知识面板必须展示降级细节，而不只是数字。

    这是本次面板的核心价值：把「安静地少一块知识」变成肉眼可见。
    """
    from pathlib import Path

    view = (
        Path(__file__).resolve().parents[2]
        / "iris_memory"
        / "web"
        / "frontend"
        / "src"
        / "views"
        / "BrainView.vue"
    ).read_text(encoding="utf-8")

    assert "partial_sources" in view, "面板没有展示「无结果的知识源」"
    assert "broken" in view, "面板没有展示「初始化失败的知识源」"
    assert "missing" in view, "面板没有展示「配置了但找不到的知识源」"


# ======================================================================
# 会话身份 SessionRef（1.5.0）
#
# 会话键已经落盘（L2 metadata.group_id、L1 发件箱、图像记忆 session_id），
# 所以这组断言有一条铁律：SessionRef.key 必须与旧的 get_session_id 逐字节
# 相同。其余断言守住「格式只有一处权威」与「不再各写一遍 getattr」。
# ======================================================================


def _load_session_module():
    """把 iris_memory/session.py 作为独立模块加载。

    它刻意零包内依赖（不 import core/platform），因此可以在没有 AstrBot
    运行时的环境下直接加载并做真实行为测试。
    """
    import importlib.util

    path = ROOT / "iris_memory" / "session.py"
    spec = importlib.util.spec_from_file_location("iris_session_under_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_session_module_is_host_free():
    """session.py 不得依赖包内模块，否则 platform 导入它会形成循环。"""
    source = _read("iris_memory/session.py")
    for line in source.splitlines():
        bare = line.strip()
        assert not bare.startswith("from .."), f"session.py 不应有包内相对导入：{bare}"
        assert not bare.startswith("from .core"), f"session.py 不应依赖 core：{bare}"
        assert "import astrbot" not in bare, f"session.py 不应依赖宿主：{bare}"


def test_session_key_matches_legacy_get_session_id():
    """SessionRef.key 必须与旧的 get_session_id 逐字节一致。

    这是数据兼容的底线：会话键已经写进 L2 metadata、L1 发件箱与图像记忆。
    """
    module = _load_session_module()
    SessionRef = module.SessionRef

    class FakeAdapter:
        """按旧 base.get_session_id 的实现作为对照。"""

        def __init__(self, group_id="", user_id="", platform="telegram"):
            self._group_id = group_id
            self._user_id = user_id
            self._platform = platform

        def get_group_id(self, event):
            return self._group_id

        def get_user_id(self, event):
            return self._user_id

        def get_platform_name(self, event):
            return self._platform

        def get_session_id(self, event):
            # 旧实现的等价复刻
            if self._group_id:
                return self._group_id
            return f"private:{self._user_id}" if self._user_id else ""

    class FakeEvent:
        def __init__(self, umo=""):
            self.unified_msg_origin = umo

    cases = [
        ("群聊", FakeAdapter("987654321", "123"), FakeEvent("telegram:GroupMessage:987654321")),
        ("私聊", FakeAdapter("", "123"), FakeEvent("telegram:FriendMessage:123")),
        ("两者皆空", FakeAdapter("", ""), FakeEvent("")),
        ("只有群号", FakeAdapter("555", ""), FakeEvent("")),
    ]
    for label, adapter, event in cases:
        ref = SessionRef.from_event(adapter, event)
        assert ref.key == adapter.get_session_id(event), (
            f"{label}：SessionRef.key 与 get_session_id 不一致"
            f"（{ref.key!r} != {adapter.get_session_id(event)!r}）"
        )


def test_session_ref_parses_umo():
    """from_umo 必须按宿主的 platform:type:session 格式解析。"""
    module = _load_session_module()
    SessionRef = module.SessionRef
    SessionKind = module.SessionKind

    group = SessionRef.from_umo("telegram:GroupMessage:987654321")
    assert group.kind is SessionKind.GROUP
    assert group.group_id == "987654321"
    assert group.key == "987654321"

    private = SessionRef.from_umo("telegram:FriendMessage:123")
    assert private.kind is SessionKind.PRIVATE
    assert private.user_id == "123"
    assert private.key == "private:123"

    # session_id 自身可含冒号（宿主用 split(":", 2)）
    colon = SessionRef.from_umo("telegram:FriendMessage:12:34")
    assert colon.key == "private:12:34"

    # 非法格式不得抛异常
    assert SessionRef.from_umo("bad-format").key == ""
    assert SessionRef.from_umo("").key == ""


def test_session_ref_prefers_legacy_key_over_platform_key():
    """platform_key 存在但不得成为默认键（默认键必须保持历史格式）。"""
    module = _load_session_module()
    SessionRef = module.SessionRef

    ref = SessionRef(platform="telegram", kind=module.SessionKind.PRIVATE, user_id="123")
    assert ref.key == "private:123", "默认键不是历史格式"
    assert ref.platform_key() == "telegram:private:123", "平台限定键未生效"

    other = SessionRef(platform="qq_official", kind=module.SessionKind.PRIVATE, user_id="123")
    assert ref.key == other.key, "默认键应保留历史碰撞（数据兼容），不在本次修"
    assert ref.platform_key() != other.platform_key(), "平台限定键应能区分跨平台同 ID"


def test_session_format_has_single_source():
    """私聊前缀与 umo 取值都必须只有一处权威定义。"""
    # 前缀常量只在 session.py 定义
    base = _read("iris_memory/platform/base.py")
    assert 'PRIVATE_SESSION_PREFIX = "private:"' not in base, (
        "platform/base.py 又自己定义了私聊前缀，格式出现第二处权威"
    )
    assert "from ..session import" in base, "platform/base.py 没有复用 session 的常量"

    # get_session_id 必须委托给 SessionRef
    assert "get_session_ref(event).key" in base, (
        "get_session_id 没有委托给 SessionRef，格式可能再次分叉"
    )

    # 不再有各写一遍的 umo 取值（session.py 是唯一权威，本身除外）
    offenders = []
    for path in (ROOT / "iris_memory").rglob("*.py"):
        if path.name == "session.py":
            continue
        text = path.read_text(encoding="utf-8-sig", errors="ignore")
        if 'getattr(event, "unified_msg_origin"' in text:
            offenders.append(str(path.relative_to(ROOT)))
    assert not offenders, f"仍有模块自行取 umo：{offenders}"


def _method_body(source: str, marker: str) -> str:
    """返回类方法从 marker 到下一个同级 ``def`` / ``@`` 之间的源码。

    ``_function_body`` 只适用于顶层函数；方法之后紧跟的是缩进 4 空格的
    ``def``，用它会把后续方法一起吞进来，导致断言误判。
    """
    start = source.index(marker)
    rest = source[start + len(marker):]
    endings = [
        index
        for index in (rest.find("\n    def "), rest.find("\n    @"), rest.find("\n\nclass "))
        if index != -1
    ]
    return rest[: min(endings)] if endings else rest


def test_session_ref_is_wired_into_business_layers():
    """会话键的派生必须经 SessionRef，不得再各写一份判断逻辑。"""
    main_src = _read("main.py")
    assert "get_session_ref(event)" in main_src, (
        "main.py 的 _resolve_session_key 没有改用 SessionRef"
    )
    body = _method_body(main_src, "def _resolve_session_key(event) -> str | None:")
    assert "sender_id = event.get_sender_id()" not in body, (
        "主动回复的会话键仍在用原始 sender_id（会绕过身份别名映射）"
    )
    assert "PRIVATE_SESSION_PREFIX" not in body, (
        "主动回复的会话键仍在自行拼接私聊前缀"
    )

    collector = _read("iris_memory/persona_evolution/collector.py")
    assert "SessionRef.from_event(" in collector, (
        "语料采集器的私聊键没有改用 SessionRef"
    )


# ======================================================================
# 品牌（1.5.1）
#
# 插件对外叫「大脑」，但**标识名不能改**——name 决定数据目录，
# 改了会让 data/plugin_data/astrbot_plugin_iris_memory/ 变成孤儿。
# 这两件事容易被一起改错，所以各钉一条断言。
# ======================================================================


def test_brand_is_brain_but_identifier_is_frozen():
    """展示名是「大脑」，识别名必须保持 astrbot_plugin_iris_memory。"""
    metadata = _read(METADATA)
    assert "astrbot_plugin_iris_memory" in metadata, "插件识别名被改动，会导致数据目录孤儿化"
    match = re.search(r"^display_name:\s*(.+?)\s*(?:#.*)?$", metadata, re.MULTILINE)
    assert match, "metadata.yaml 缺少 display_name"
    assert match.group(1).strip() == "大脑", (
        f"展示名应为「大脑」，实际为「{match.group(1).strip()}」"
    )


def test_brain_logo_and_ui_brand():
    """图标与前端品牌文案必须同步为大脑。"""
    logo = ROOT / "logo.png"
    assert logo.is_file(), "缺少插件图标 logo.png"
    assert logo.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n", "logo.png 不是合法 PNG"

    app = _read("iris_memory/web/frontend/src/App.vue")
    assert 'title="大脑"' in app, "侧边栏品牌名没有改为「大脑」"
    assert "mdi-brain" in app, "侧边栏品牌图标没有改为大脑图标"

    html = _read("iris_memory/web/frontend/index.html")
    assert "<title>大脑 - AstrBot</title>" in html, "页面标题没有改为「大脑」"


# ======================================================================
# 私聊跨用户隔离（4.00.0 修复）
#
# 私聊记忆统一落在空群桶（platform 层把 private:<id> 还原为 ""），
# group_id 为空时旧的检索逻辑完全不过滤 —— 用户 A 的私聊记忆会被注入到
# 用户 B 的 prompt 再由模型复述出去。这是数据保密性问题，不是体验问题。
#
# 两道守卫：
# 1. 检索层必须保留 user_id 参数，并在两条检索路（向量 + 关键词）上过滤；
# 2. 注入链路必须真的把 user_id 传下去，否则参数形同虚设。
# ======================================================================


def test_l2_retrieval_supports_user_isolation():
    """向量路与关键词路都必须带 user_id 并做归属过滤。"""
    adapter = _read("iris_memory/l2_memory/adapter.py")

    assert "def _metadata_owned_by(" in adapter, "用户归属判定函数被删除了"

    # 三个检索入口都要暴露 user_id
    for sig in (
        "async def retrieve(",
        "def _search_with_vector(",
        "def _search_with_keyword(",
        "async def retrieve_hybrid(",
    ):
        assert sig in adapter, f"检索入口被删除：{sig}"

    # 向量路的过滤分支必须在，且必须真的 continue 掉越权记忆
    vec_body = _function_body(adapter, "def _search_with_vector(")
    assert "user_id" in vec_body, "_search_with_vector 丢了 user_id 参数"
    assert "_metadata_owned_by(row_metadata, user_id)" in vec_body, (
        "向量路没有按用户归属过滤，私聊记忆会跨用户泄漏"
    )

    # 关键词路（FTS）同样必须过滤 —— 只修一路等于没修
    kw_body = _function_body(adapter, "def _search_with_keyword(")
    assert "user_id" in kw_body, "_search_with_keyword 丢了 user_id 参数"
    assert (
        "json_extract(m.metadata, '$.user_id') = ?" in kw_body
        and "active_users" in kw_body
    ), "关键词路没有按用户归属过滤，FTS 会绕过私聊隔离"


def test_private_isolation_is_wired_into_injection():
    """注入链路必须把私聊用户 ID 传进检索，否则隔离不会生效。"""
    hook = _read(REQUEST_HOOK)

    assert "user_id=user_id" in hook, "L2 注入没有把 user_id 传给检索"
    # 私聊判定：群号为空的会话才按用户过滤，群聊保持原行为
    assert "if not group_id" in hook, "缺少「私聊才按用户隔离」的判定"

    # 工具侧同样要传，否则 LLM 工具能绕过隔离读到别人的私聊记忆
    tool = _read("iris_memory/tools/search_memory.py")
    assert "user_id=user_id if not group_id else None" in tool, (
        "search_memory 工具没有传 user_id，可绕过私聊隔离"
    )


def test_private_isolation_regression_suite_exists():
    """行为级回归测试必须在位（守卫只查存在性，行为由该文件保证）。"""
    path = ROOT / "tests/l2_memory/test_private_isolation.py"
    assert path.is_file(), "私聊隔离的回归测试文件被删除了"
    body = path.read_text(encoding="utf-8-sig")
    assert "test_user_cannot_read_other_users_private_memory" in body, (
        "核心用例「A 的记忆 B 读不到」被删除了"
    )
    assert "test_group_chat_behavior_unchanged" in body, "群聊不回归的用例被删除了"


# ======================================================================
# 暗语候选删除（4.01.0）
#
# 候选簇是运行时聚合视图：一个簇对应 jargon_candidate 里多条同源片段。
# 删除必须按簇展开后的成员 ID 逐条删除 —— 只删「代表行」时，其余片段会在
# 下一轮聚合里重新成簇，表现为「删了又回来」。这条语义极易被后续改动
# 退回成按单 id 删除，所以必须由守卫钉住。
# ======================================================================


def test_jargon_candidate_delete_expands_cluster():
    """删除候选必须按簇成员展开，且清理证据行。"""
    storage_src = _read("iris_memory/learning/storage.py")

    assert "def delete_jargon_candidates(" in storage_src, (
        "暗语候选删除方法被删除了"
    )
    body = _function_body(storage_src, "def delete_jargon_candidates(")
    assert "jargon_candidate_daily" in body, "删除候选没有清理证据行，会留下孤儿"
    assert "jargon_candidate WHERE id IN" in body, "删除候选没有按 id 批量删除"

    # 前端必须传簇的 candidate_ids，而不是代表行 id
    view = _read("iris_memory/web/frontend/src/views/LearningView.vue")
    assert "confirmDeleteCandidate" in view, "候选表格的删除入口被删除了"
    assert "item.candidate_ids" in view, (
        "前端没有用 candidate_ids 删除，只删代表行会让簇重新出现"
    )

    api = _read("iris_memory/web/frontend/src/api/learning.ts")
    assert "deleteJargonCandidates" in api, "前端候选删除 API 封装被删除了"
    assert "candidate_ids: candidateIds" in api, "候选删除 API 没有传 candidate_ids"

    # 后端路由必须在位
    routes = _read("iris_memory/web/routes/learning.py")
    assert "candidates/delete" in routes, "候选删除路由被删除了"
    assert "def delete_jargon_candidates(" in routes, "候选删除处理器被删除了"


def test_jargon_candidate_delete_regression_suite_exists():
    """「删了又回来」的回归用例必须在位。"""
    path = ROOT / "tests/learning/test_storage.py"
    body_path_text = path.read_text(encoding="utf-8-sig")
    assert "test_delete_cluster_removes_all_member_fragments" in body_path_text, (
        "簇删除的核心回归用例被删除了"
    )


# ======================================================================
# 好感度归属：情绪中枢（4.03.0）
#
# 合并前好感度在画像（profile.favorability）和情绪中枢（emotion.affection）
# 各存一份，两套 LLM 分析各自累加、互相覆盖，模型还会同时看到两个
# 「好感度」数字。现统一由情绪中枢维护，画像停止演化。
#
# 这三条守卫钉住归属关系，防止后续改动又把双写加回来。
# ======================================================================


def test_favorability_owned_by_emotion():
    """画像不再演化 favorability，且由配置开关控制可回退。"""
    defaults = _read("iris_memory/config/defaults.py")
    assert "favorability_owned_by_emotion" in defaults, (
        "好感度归属开关被删除了，无法回退到画像维护"
    )

    user_profile = _read("iris_memory/profile/user_profile.py")
    body = _function_body(user_profile, "async def update_from_analysis(")
    assert "favorability_owned_by_emotion" in body, (
        "画像更新没有检查归属开关，会与情绪中枢重复演化好感度"
    )

    analyzer = _read("iris_memory/profile/analyzer.py")
    fav = _function_body(analyzer, "def _favorability_enabled(")
    assert "favorability_owned_by_emotion" in fav, (
        "画像分析仍在产出 favorability_delta，会产生第二套好感度"
    )


def test_favorability_injected_once_only():
    """好感度只能注入一次：归情绪中枢时画像侧不再输出。"""
    hook = _read(REQUEST_HOOK)
    assert "favorability_owned_by_emotion" in hook, (
        "注入链路没有检查归属开关，模型会看到两个好感度数字"
    )
    # 情绪中枢的注入必须保留好感度
    component = _read("iris_memory/emotion/component.py")
    assert "好感 " in component or "好感度" in component, (
        "情绪中枢不再注入好感度，合并后就没有任何地方显示它了"
    )


def test_emotion_seeds_affection_from_profile():
    """老用户的画像好感度必须能迁入情绪中枢，否则会被重置成初值。"""
    component = _read("iris_memory/emotion/component.py")
    assert "def _seed_affection_from_profile(" in component, (
        "缺少好感度迁移函数，老用户的历史好感度会丢失"
    )
    update = _function_body(component, "async def record_turn(")
    assert "_seed_affection_from_profile(" in update, (
        "迁移函数没有被调用，老用户好感度不会迁入"
    )


def test_merge_weight_policy_is_documented():
    """合并重复能力时的权重约定必须留在维护手册里。

    这条规则来自一次真实合并（好感度在画像与情绪中枢各存一份）：
    系统累积值权重 5~7、用户手工值权重 3~5，以系统值为主。
    规则本身是人工决策，代码无法自证，只能靠文档承载；这里钉住它的存在，
    防止后续整理文档时被删掉、下次合并又从头讨论一遍。
    """
    doc = _read("MAINTENANCE.md")
    assert "规则 6" in doc, "合并权重规则（规则 6）被删除了"
    assert "0.5~0.7" in doc or "0.5–0.7" in doc, (
        "系统值权重区间被改动或删除"
    )
    assert "0.3~0.5" in doc or "0.3–0.5" in doc, (
        "用户手工值权重区间被改动或删除"
    )
