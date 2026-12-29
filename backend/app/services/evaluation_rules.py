"""Pure compatibility rules: no database access, so they can be tested on their own.

expected_value formats:
    RAM, STORAGE       {"mb": <positive int>}
    CPU_CORES          {"cores": <positive int>}
    CPU_ARCHITECTURE   {"architectures": ["x64", ...]}
    GPU                {"models": ["<exact model name>", ...]}
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

ENGINE_VERSION = "rules-1"
ARCHITECTURES = ("x86", "x64", "arm64", "other")


@dataclass(frozen=True)
class Item:
    component: str
    requirement_type: str
    expected_value: dict[str, Any]
    actual_value: dict[str, Any] | None
    result: str
    explanation: str
    severity: str  # not a column on compatibility_check_items


def _positive_int(value: object) -> bool:
    return type(value) is int and value > 0


def _strings(value: object) -> bool:
    return (
        isinstance(value, list)
        and bool(value)
        and all(isinstance(entry, str) and entry.strip() for entry in value)
    )


def expected_value_error(component: str, expected: Mapping[str, Any]) -> str | None:
    """Return why expected_value is invalid for the component, or None if it is valid."""
    keys = {
        "RAM": "mb",
        "STORAGE": "mb",
        "CPU_CORES": "cores",
        "CPU_ARCHITECTURE": "architectures",
        "GPU": "models",
    }
    key = keys.get(component)
    if key is None:
        return f"unknown component {component!r}"
    if set(expected) != {key}:
        return f"{component} expects exactly the key {key!r}"
    value = expected[key]
    if key in ("mb", "cores"):
        return None if _positive_int(value) else f"{key!r} must be a positive integer"
    if not _strings(value):
        return f"{key!r} must be a non-empty list of strings"
    if key == "architectures" and not set(value) <= set(ARCHITECTURES):
        return f"architectures must be among {', '.join(ARCHITECTURES)}"
    return None


def _compare(
    component: str, expected: Mapping[str, Any], device: Mapping[str, Any]
) -> tuple[bool | None, dict[str, Any] | None, str]:
    """Return (met, actual_value, explanation). met is None when it cannot be determined."""
    error = expected_value_error(component, expected)
    if error:
        return None, None, f"Requirement cannot be evaluated: {error}."

    if component in ("RAM", "CPU_CORES"):
        field, key = ("ram_mb", "mb") if component == "RAM" else ("cpu_cores", "cores")
        have, need = device[field], expected[key]
        return have >= need, {key: have}, f"{component}: device has {have}, needs {need}."

    if component == "STORAGE":
        free, total = device["storage_available_mb"], device["storage_total_mb"]
        need = expected["mb"]
        if free is not None:
            return free >= need, {"mb": free}, f"Storage: {free} MB free, needs {need} MB."
        if total is not None and total < need:
            return False, {"total_mb": total}, f"Storage: {total} MB in total, needs {need} MB."
        return None, None, "Available storage is not recorded for this device."

    if component == "CPU_ARCHITECTURE":
        have = device["cpu_architecture"]
        if have == "other":
            return None, None, "Device CPU architecture is recorded only as 'other'."
        allowed = expected["architectures"]
        return have in allowed, {"architecture": have}, f"CPU architecture is {have}."

    # GPU: models cannot be ranked, so anything but an exact match is undetermined.
    model = device["gpu_model"]
    if model and model.strip().lower() in {m.strip().lower() for m in expected["models"]}:
        return True, {"model": model}, f"GPU {model} is a listed model."
    return None, None, "The device GPU is not a listed model and GPUs cannot be ranked."


def evaluate_requirement(
    component: str,
    requirement_type: str,
    severity: str,
    expected: Mapping[str, Any],
    device: Mapping[str, Any],
) -> Item:
    met, actual, explanation = _compare(component, expected, device)
    if met is None:
        result = "UNKNOWN"
    elif met:
        result = "PASS"
    else:
        result = "FAIL" if severity == "MANDATORY" else "WARNING"
    return Item(
        component, requirement_type, dict(expected), actual, result, explanation, severity
    )


def evaluate_os(device_os_id: str, support: Mapping[str, str]) -> Item:
    """support maps operating system id to SUPPORTED, LIMITED or UNSUPPORTED."""
    status = support.get(device_os_id)
    result = {"SUPPORTED": "PASS", "LIMITED": "WARNING", "UNSUPPORTED": "FAIL"}.get(
        status or "", "UNKNOWN"
    )
    explanation = (
        f"The device operating system is declared {status}."
        if status
        else "No support statement exists for the device operating system."
    )
    return Item(
        "OPERATING_SYSTEM",
        "OS_SUPPORT",
        {"declared": dict(support)},
        {"operating_system_id": device_os_id} if status else None,
        result,
        explanation,
        "MANDATORY",
    )


def overall_status(items: Iterable[Item]) -> str:
    items = list(items)
    if not items:
        return "INDETERMINATE"
    if any(i.result == "FAIL" for i in items):
        return "INCOMPATIBLE"
    if any(i.result == "UNKNOWN" and i.severity == "MANDATORY" for i in items):
        return "INDETERMINATE"
    # An unmet recommendation is reported on its item but does not qualify the verdict.
    if any(i.result == "WARNING" and i.requirement_type != "RECOMMENDED" for i in items):
        return "CONDITIONALLY_COMPATIBLE"
    return "COMPATIBLE"
