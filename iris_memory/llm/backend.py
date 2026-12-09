"""推断后端抽象：大脑访问模型的唯一通道。

为什么需要这层
--------------

`LLMManager` 原先直接依赖宿主的四个内部接口：

- ``context.llm_generate(...)``
- ``context.get_provider_by_id(...)``
- ``context.provider_manager``
- ``context.get_using_provider()``

并 ``from astrbot.core.provider.provider import Provider``。
``astrbot.core.*`` 属宿主**内部实现**，不是承诺稳定的插件 API —— 宿主升级时
类名与方法签名可以随时变化，届时 dream / persona_evolution / proactive 的
**全部推理会一起失效**。

把上述四点收进 ``InferenceBackend`` 后，``LLMManager`` 只认识本协议：

- 换宿主 → 换一个后端实现，业务代码不动；
- 直连 OpenAI / Anthropic / 本地模型 → 新增一个后端，不动业务代码；
- 单元测试 → 用假后端替换，不启动 AstrBot。

这是 `BRAIN.md` 第四节「推断层（待自治）」的落地形态。
"""

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Protocol, runtime_checkable


@dataclass
class InferenceResult:
    """一次推断的归一化结果。

    把宿主的 ``LLMResponse`` 归一成这个结构，业务层就不必认识宿主类型。

    Attributes:
        text: 生成的文本。
        input_tokens: 输入 token 数（含缓存部分），未知为 0。
        output_tokens: 输出 token 数，未知为 0。
        provider_id: 实际使用的 Provider ID。
    """

    text: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    provider_id: str = ""


@runtime_checkable
class InferenceBackend(Protocol):
    """推断后端协议。

    实现者需要提供「取默认 Provider」「走宿主钩子链生成」「直连 Provider」三件事。
    """

    def default_provider_id(self) -> Optional[str]:
        """返回宿主当前默认对话 Provider 的 ID，没有则 None。"""
        ...

    async def generate_via_host(
        self,
        *,
        prompt: str,
        contexts: List[Dict[str, Any]],
        provider_id: str,
    ) -> InferenceResult:
        """经宿主 ``llm_generate`` 生成（会触发宿主的 on_llm_request 钩子链）。

        Args:
            prompt: 输入提示词。
            contexts: 上下文消息列表。
            provider_id: 目标 Provider ID。

        Returns:
            归一化结果。
        """
        ...

    async def chat(
        self,
        *,
        prompt: str,
        contexts: List[Dict[str, Any]],
        system_prompt: Optional[str],
        image_urls: Optional[List[str]],
        provider_id: str,
    ) -> InferenceResult:
        """直接调用 Provider 生成（**绕过**宿主钩子链）。

        用于插件内部调用（图片解析、总结器、画像分析、情绪潜意识等），
        避免递归触发钩子与不必要的上下文注入。

        Args:
            prompt: 输入提示词。
            contexts: 上下文消息列表。
            system_prompt: 系统提示词，None 表示不设置。
            image_urls: 图片 URL 列表（HTTP 或 base64 data URL）。
            provider_id: 目标 Provider ID。

        Returns:
            归一化结果。

        Raises:
            RuntimeError: Provider 不存在或不可用。
        """
        ...


def extract_usage(response: Any) -> tuple[int, int]:
    """从任意带 ``usage`` 的响应对象里取 (input_tokens, output_tokens)。

    兼容不同 Provider 的 usage 实现，缺失时按 0 处理。保持 duck-typing，
    因此不引入宿主类型。

    Args:
        response: 响应对象。

    Returns:
        ``(input_tokens, output_tokens)``。
    """
    usage = getattr(response, "usage", None)
    if not usage:
        return 0, 0
    input_tokens = int(getattr(usage, "input_other", 0) or 0) + int(
        getattr(usage, "input_cached", 0) or 0
    )
    output_tokens = int(getattr(usage, "output", 0) or 0)
    return input_tokens, output_tokens


__all__ = [
    "InferenceBackend",
    "InferenceResult",
    "extract_usage",
]
