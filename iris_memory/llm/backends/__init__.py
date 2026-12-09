"""推断后端实现。

`InferenceBackend` 是协议（`..backend`），这里是具体实现。
当前只有 `AstrBotInferenceBackend`（借用宿主 Provider）。

未来若要让大脑脱离宿主独立运行，在这里新增实现即可，业务层无需改动：

- ``openai.py`` / ``anthropic.py``：直连模型 API
- ``local.py``：本地推理服务
"""

from .astrbot import AstrBotInferenceBackend

__all__ = ["AstrBotInferenceBackend"]
