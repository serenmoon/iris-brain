"""
Iris Chat Memory - LLM 调用模块

提供统一的 LLM 调用接口和统计管理。
阶段 5 已完成，总结功能正式可用。
"""

from .caller import LLMCaller
from .manager import LLMManager
from .backend import InferenceBackend, InferenceResult, extract_usage
from .backends import AstrBotInferenceBackend
from .token_stats import TokenUsage, TokenStatsManager
from .call_log import CallLog
from .governor import (
    GovernorSettings,
    LLMCircuitOpenError,
    LLMCallGovernor,
    LLMGovernorError,
    LLMLease,
    LLMQueueFullError,
    LLMQueueTimeoutError,
)
from .policy import CallPriority, priority_for_module
from .budget import (
    LLMCallBudget,
    LLMCallBudgetExceeded,
    current_llm_call_budget,
    use_llm_call_budget,
)
from ..llm_modules import ALL_LLM_MODULES

__all__ = [
    # 协议接口
    "LLMCaller",
    # 推断后端
    "InferenceBackend",
    "InferenceResult",
    "AstrBotInferenceBackend",
    "extract_usage",
    # 核心组件
    "LLMManager",
    # Token 统计
    "TokenUsage",
    "TokenStatsManager",
    # 调用日志
    "CallLog",
    "CallPriority",
    "GovernorSettings",
    "LLMCallGovernor",
    "LLMCircuitOpenError",
    "LLMGovernorError",
    "LLMLease",
    "LLMQueueFullError",
    "LLMQueueTimeoutError",
    "priority_for_module",
    "LLMCallBudget",
    "LLMCallBudgetExceeded",
    "current_llm_call_budget",
    "use_llm_call_budget",
    "ALL_LLM_MODULES",
]
