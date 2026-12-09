#!/usr/bin/env python3
"""无需安装 pytest 的 Fork 守卫测试运行器。

为什么需要它
------------
``tests/fork/test_fork_features.py`` 里的断言全部是纯 ``assert``，不依赖
``pytest`` 的任何特性。但真实环境里经常没有装 pytest（例如只在 AstrBot
里装了插件、或临时机器），此时：

- ``.githooks/pre-push`` 会因 ``python -m pytest tests/fork -q`` 失败而阻止推送；
- 直接 ``import`` 测试文件也没有入口可跑。

本脚本用标准库把该文件当模块加载并逐个调用 ``test_*`` 函数，行为与
``pytest tests/fork -q`` 等价（顺序、断言、退出码一致），用于在缺少
pytest 的环境里自检。

用法
----
    python scripts/run_guard.py              # 全部
    python scripts/run_guard.py session      # 只跑名字含 session 的
    python scripts/run_guard.py -q           # 只输出汇总

退出码：0 全部通过；1 有失败（可直接用于 CI / 钩子）。
"""

from __future__ import annotations

import importlib.util
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "tests" / "fork" / "test_fork_features.py"


def load_guard_module(target: Path):
    """把守卫测试文件当普通模块加载。

    Args:
        target: 测试文件路径。

    Returns:
        已加载的模块对象。
    """
    spec = importlib.util.spec_from_file_location("fork_guard_under_test", target)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"无法加载守卫测试：{target}")
    module = importlib.util.module_from_spec(spec)
    # 注册到 sys.modules，便于测试内部做相对/绝对导入
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def main(argv: list[str]) -> int:
    quiet = "-q" in argv or "--quiet" in argv
    filters = [a for a in argv if not a.startswith("-")]

    if not TARGET.is_file():
        print(f"找不到守卫测试文件：{TARGET}", file=sys.stderr)
        return 1

    try:
        module = load_guard_module(TARGET)
    except Exception:
        print("守卫测试加载失败（文件本身有语法或导入错误）：", file=sys.stderr)
        traceback.print_exc()
        return 1

    names = sorted(name for name in dir(module) if name.startswith("test_"))
    if filters:
        names = [n for n in names if any(f in n for f in filters)]
        if not names:
            print(f"没有匹配 {filters} 的用例", file=sys.stderr)
            return 1

    passed = 0
    failures: list[tuple[str, str]] = []

    for name in names:
        func = getattr(module, name)
        if not callable(func):
            continue
        try:
            func()
            passed += 1
            if not quiet:
                print(f"PASS  {name}")
        except AssertionError as exc:
            failures.append((name, str(exc) or "断言失败"))
            print(f"FAIL  {name}")
            print(f"      {exc}")
        except Exception as exc:  # noqa: BLE001 - 任何异常都算失败
            failures.append((name, f"{type(exc).__name__}: {exc}"))
            print(f"ERROR {name}")
            traceback.print_exc()

    total = passed + len(failures)
    print()
    print(f"守卫测试：{total} 项，通过 {passed}，失败 {len(failures)}")

    if failures:
        print()
        print("失败清单：")
        for name, reason in failures:
            print(f"  - {name}: {reason}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
