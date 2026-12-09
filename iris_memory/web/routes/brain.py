"""大脑状态 API 路由

把「大脑」的三块新增能力暴露到面板，便于观察与调节：

- **情绪中枢**：自身双驱状态、用户情绪列表、好感分布、重置；
- **知识层**：知识源名单、检索健康（降级/缺口）、最近一次探针结果；
- **推断后端**：当前后端类型、并发与队列指标、令牌消耗。

设计原则：**只读为主**。除了「重置某用户情绪」这一项，全部是观察接口——
大脑状态应当可观测，但不该被随手篡改。
"""

from quart import jsonify, request

from ...core import get_component_manager, get_logger

logger = get_logger("web.brain")

PLUGIN_NAME = "astrbot_plugin_iris_memory"


# ----------------------------------------------------------------------
# 工具
# ----------------------------------------------------------------------


def _emotion_payload(manager) -> dict:
    """收集情绪中枢状态。"""
    component = manager.get_available_component("emotion")
    if not component:
        return {"available": False, "reason": "情绪中枢未启用或未就绪"}

    persona_id = request.args.get("persona_id") or "default"
    try:
        stats = component.stats(persona_id)
        stats["personas"] = component.available_personas()
        stats["persona_id"] = persona_id
        return stats
    except Exception as exc:
        logger.warning(f"读取情绪统计失败：{exc}")
        return {"available": False, "reason": str(exc)}


def _kb_payload(manager) -> dict:
    """收集知识层状态。"""
    component = manager.get_available_component("knowledge")
    if not component:
        return {"available": False, "reason": "知识层未启用或未就绪"}
    try:
        return component.stats()
    except Exception as exc:
        logger.warning(f"读取知识统计失败：{exc}")
        return {"available": False, "reason": str(exc)}


def _llm_payload(manager) -> dict:
    """收集推断后端状态。"""
    component = manager.get_component("llm_manager")
    if not component:
        return {"available": False, "reason": "LLMManager 未就绪"}

    backend = getattr(component, "_backend", None)
    payload = {
        "available": bool(getattr(component, "is_available", False)),
        "backend": type(backend).__name__ if backend is not None else "",
        "backend_isolated": backend is not None,
    }
    try:
        payload["governor"] = component.get_governor_metrics()
    except Exception as exc:
        payload["governor"] = {"error": str(exc)}
    return payload


# ----------------------------------------------------------------------
# 接口
# ----------------------------------------------------------------------


async def get_overview():
    """一次取回三块状态，供面板首屏渲染。"""
    try:
        manager = get_component_manager()
        if manager is None:
            return jsonify({"success": False, "error": "组件管理器未就绪"}), 503

        return jsonify(
            {
                "success": True,
                "emotion": _emotion_payload(manager),
                "kb": _kb_payload(manager),
                "llm": _llm_payload(manager),
            }
        )
    except Exception as e:
        logger.error(f"获取大脑概览失败：{e}", exc_info=True)
        return jsonify({"success": False, "error": "内部错误，详见服务日志"}), 500


async def get_emotion_users():
    """列出用户情绪状态。"""
    try:
        manager = get_component_manager()
        component = manager.get_available_component("emotion") if manager else None
        if not component:
            return jsonify({"success": False, "error": "情绪中枢未启用"}), 503

        persona_id = request.args.get("persona_id") or "default"
        limit_arg = request.args.get("limit")
        try:
            limit = max(1, min(int(limit_arg), 1000)) if limit_arg else 200
        except ValueError:
            return jsonify({"success": False, "error": "limit 必须为整数"}), 400

        users = component.list_users(persona_id, limit=limit)
        # 好感分档，供前端画分布条
        buckets = {"(0,20)": 0, "[20,40)": 0, "[40,60)": 0, "[60,80)": 0, "[80,100]": 0}
        for user in users:
            value = float(user.get("affection") or 0.0)
            if value < 20:
                buckets["(0,20)"] += 1
            elif value < 40:
                buckets["[20,40)"] += 1
            elif value < 60:
                buckets["[40,60)"] += 1
            elif value < 80:
                buckets["[60,80)"] += 1
            else:
                buckets["[80,100]"] += 1

        return jsonify(
            {
                "success": True,
                "persona_id": persona_id,
                "users": users,
                "count": len(users),
                "buckets": buckets,
            }
        )
    except Exception as e:
        logger.error(f"获取用户情绪列表失败：{e}", exc_info=True)
        return jsonify({"success": False, "error": "内部错误，详见服务日志"}), 500


async def reset_emotion():
    """把某用户的情绪重置为默认值。

    这是本组接口中**唯一**的写操作：情绪被极端历史事件推歪时，
    需要一个可控的复位手段。
    """
    try:
        manager = get_component_manager()
        component = manager.get_available_component("emotion") if manager else None
        if not component:
            return jsonify({"success": False, "error": "情绪中枢未启用"}), 503

        data = await request.get_json(silent=True) or {}
        user_id = str(data.get("user_id") or "").strip()
        persona_id = str(data.get("persona_id") or "default").strip() or "default"
        if not user_id:
            return jsonify({"success": False, "error": "缺少 user_id"}), 400

        ok = component.reset_user(user_id, persona_id)
        if not ok:
            return jsonify({"success": False, "error": "重置失败"}), 500

        logger.info(f"已重置用户情绪：user={user_id} persona={persona_id}")
        return jsonify({"success": True, "user_id": user_id, "persona_id": persona_id})
    except Exception as e:
        logger.error(f"重置用户情绪失败：{e}", exc_info=True)
        return jsonify({"success": False, "error": "内部错误，详见服务日志"}), 500


async def probe_kb():
    """主动跑一次知识检索探针。

    用途：配置知识库后立即验证是否真的连得上，而不必等到真实对话。
    查询词取 `q` 参数，留空则用一个中性词。
    """
    try:
        manager = get_component_manager()
        component = manager.get_available_component("knowledge") if manager else None
        if not component:
            return jsonify({"success": False, "error": "知识层未启用"}), 503

        query = (request.args.get("q") or "").strip() or "测试"
        outcome = await component.search(query)
        return jsonify(
            {
                "success": True,
                "query": query,
                "outcome": outcome.to_dict(),
                "preview": component.format_for_injection(outcome),
            }
        )
    except Exception as e:
        logger.error(f"知识探针失败：{e}", exc_info=True)
        return jsonify({"success": False, "error": "内部错误，详见服务日志"}), 500


def register_brain_routes(context) -> None:
    prefix = f"/{PLUGIN_NAME}/brain"

    routes = [
        (f"{prefix}/overview", get_overview, ["GET"], "大脑状态概览"),
        (f"{prefix}/emotion/users", get_emotion_users, ["GET"], "用户情绪列表"),
        (f"{prefix}/emotion/reset", reset_emotion, ["POST"], "重置用户情绪"),
        (f"{prefix}/kb/probe", probe_kb, ["GET"], "运行知识检索探针"),
    ]

    for route, handler, methods, desc in routes:
        context.register_web_api(route, handler, methods, desc)
