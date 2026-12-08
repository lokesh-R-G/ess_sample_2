"""
Execution Tracer for ESS & HRMS Integration Testing.

Non-invasively wraps actual application components during a test run to record
which resolvers, engines, and services were invoked, how many times, their
inputs/outputs, and any exceptions.
"""
from __future__ import annotations

import functools
import inspect
from dataclasses import dataclass, field
from typing import Any, Callable, Optional


@dataclass
class TraceEvent:
    component: str
    method: str
    invocation_count: int = 0
    inputs: list[dict[str, Any]] = field(default_factory=list)
    outputs: list[Any] = field(default_factory=list)
    exceptions: list[str] = field(default_factory=list)
    status: str = "NOT_CALLED"  # EXECUTED | FAILED | NOT_CALLED


class ExecutionTracer:
    def __init__(self) -> None:
        self.events: dict[str, TraceEvent] = {}

    def _key(self, component: str, method: str) -> str:
        return f"{component}.{method}"

    def register_expected(self, component: str, method: str) -> None:
        k = self._key(component, method)
        if k not in self.events:
            self.events[k] = TraceEvent(component=component, method=method)

    def wrap_method(self, obj: Any, method_name: str, component_name: str) -> None:
        """Wrap an instance or class method to trace its execution."""
        if not hasattr(obj, method_name):
            return
        orig = getattr(obj, method_name)
        k = self._key(component_name, method_name)
        self.register_expected(component_name, method_name)

        if inspect.iscoroutinefunction(orig):
            @functools.wraps(orig)
            async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
                ev = self.events[k]
                ev.invocation_count += 1
                ev.inputs.append({"args_len": len(args), "kwargs": list(kwargs.keys())})
                try:
                    res = await orig(*args, **kwargs)
                    ev.status = "EXECUTED"
                    ev.outputs.append(_summarize_output(res))
                    return res
                except Exception as exc:
                    ev.status = "FAILED"
                    ev.exceptions.append(f"{type(exc).__name__}: {exc}")
                    raise

            setattr(obj, method_name, async_wrapper)
        else:
            @functools.wraps(orig)
            def sync_wrapper(*args: Any, **kwargs: Any) -> Any:
                ev = self.events[k]
                ev.invocation_count += 1
                ev.inputs.append({"args_len": len(args), "kwargs": list(kwargs.keys())})
                try:
                    res = orig(*args, **kwargs)
                    ev.status = "EXECUTED"
                    ev.outputs.append(_summarize_output(res))
                    return res
                except Exception as exc:
                    ev.status = "FAILED"
                    ev.exceptions.append(f"{type(exc).__name__}: {exc}")
                    raise

            setattr(obj, method_name, sync_wrapper)

    def summary(self) -> list[dict[str, Any]]:
        return [
            {
                "component": ev.component,
                "method": ev.method,
                "invocation_count": ev.invocation_count,
                "status": ev.status,
                "exceptions": ev.exceptions,
                "outputs": ev.outputs,
            }
            for ev in self.events.values()
        ]


def _summarize_output(res: Any) -> Any:
    if res is None:
        return None
    if isinstance(res, (str, int, float, bool)):
        return res
    if isinstance(res, dict):
        return {k: res[k] for k in list(res.keys())[:10]}
    if isinstance(res, (list, tuple)):
        return f"<{type(res).__name__} len={len(res)}>"
    return f"<{type(res).__name__}>"
