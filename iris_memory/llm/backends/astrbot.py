"""AstrBot 宿主推断后端。

**本文件是 `iris_memory` 中唯一允许出现 `astrbot.core.*` 内部导入的地方之一**
（另一处是 `platform/` 适配器）。所有对宿主 Provider 机制的猜测、回退与兼容
都收在这里；业务层只依赖 `InferenceBackend` 协议。

宿主升级若改了 Provider 的内部结构，只需要改这一个文件。
"""

from typing import Any, Dict, List, Optional

from ...core import get_logger
from ..backend import InferenceResult, extract_usage

logger = get_logger("llm.backends.astrbot")


class AstrBotInferenceBackend:
    """用 AstrBot 的 Context 实现推断后端。

    结构上即满足 `InferenceBackend` 协议（Protocol 不需要显式继承），
    因此可以直接传给 `LLMManager`。

    Args:
        context: AstrBot 的 Context 对象。
    """

    def __init__(self, context: Any):
        self._context = context

    # ------------------------------------------------------------------
    # Provider 发现
    # ------------------------------------------------------------------

    def default_provider_id(self) -> Optional[str]:
        """取宿主当前默认对话 Provider 的 ID。"""
        try:
            provider = self._context.get_using_provider()
            if not provider:
                return None
            meta = provider.meta()
            return getattr(meta, "id", None)
        except Exception as exc:
            logger.debug(f"获取默认 Provider 失败：{exc}")
            return None

    def resolve_provider(self, provider_id: str) -> Any:
        """按 ID 取 Provider 实例。

        两条路径：优先公开的 ``get_provider_by_id``，回退到
        ``provider_manager.inst_map``（后者是内部结构，因此整个方法都包在
        try 里，任何异常都降级为 None）。

        Args:
            provider_id: Provider ID。

        Returns:
            Provider 实例，不可用时返回 None。
        """
        try:
            getter = getattr(self._context, "get_provider_by_id", None)
            if callable(getter):
                provider = getter(provider_id)
                if provider:
                    return provider

            provider_manager = getattr(self._context, "provider_manager", None)
            inst_map = getattr(provider_manager, "inst_map", None)
            if isinstance(inst_map, dict):
                return inst_map.get(provider_id)
        except Exception as exc:
            logger.debug(f"获取 Provider 实例失败：{exc}")
        return None

    # ------------------------------------------------------------------
    # 推断
    # ------------------------------------------------------------------

    async def generate_via_host(
        self,
        *,
        prompt: str,
        contexts: List[Dict[str, Any]],
        provider_id: str,
    ) -> InferenceResult:
        """经宿主 ``llm_generate`` 生成（会触发宿主钩子链）。"""
        response = await self._context.llm_generate(
            chat_provider_id=provider_id,
            prompt=prompt,
            contexts=contexts or [],
        )
        input_tokens, output_tokens = extract_usage(response)
        return InferenceResult(
            text=getattr(response, "completion_text", "") or "",
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            provider_id=provider_id,
        )

    async def chat(
        self,
        *,
        prompt: str,
        contexts: List[Dict[str, Any]],
        system_prompt: Optional[str],
        image_urls: Optional[List[str]],
        provider_id: str,
    ) -> InferenceResult:
        """直接调用 Provider（绕过宿主钩子链）。"""
        provider = self.resolve_provider(provider_id)
        if provider is None:
            raise RuntimeError(
                f"Provider 实例不可用：{provider_id}。"
                "请检查 AstrBot 中该 Provider 是否已启用。"
            )

        response = await provider.text_chat(
            prompt=prompt,
            contexts=contexts or [],
            system_prompt=system_prompt,
            image_urls=image_urls,
        )
        input_tokens, output_tokens = extract_usage(response)
        return InferenceResult(
            text=getattr(response, "completion_text", "") or "",
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            provider_id=provider_id,
        )


__all__ = ["AstrBotInferenceBackend"]
