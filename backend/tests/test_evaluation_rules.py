"""Runs without a database."""

from app.services.evaluation_rules import (
    evaluate_os,
    evaluate_requirement,
    expected_value_error,
    overall_status,
)

DEVICE = {
    "ram_mb": 8192,
    "cpu_cores": 4,
    "cpu_architecture": "x64",
    "gpu_model": "RTX 3060",
    "storage_total_mb": 1000,
    "storage_available_mb": 500,
}


def check(component, expected, *, kind="MINIMUM", severity="MANDATORY", **device):
    return evaluate_requirement(component, kind, severity, expected, DEVICE | device)


def test_each_component_can_pass_and_fail() -> None:
    assert check("RAM", {"mb": 8192}).result == "PASS"
    assert check("RAM", {"mb": 8193}).result == "FAIL"
    assert check("CPU_CORES", {"cores": 4}).result == "PASS"
    assert check("CPU_CORES", {"cores": 8}).result == "FAIL"
    assert check("CPU_ARCHITECTURE", {"architectures": ["x64"]}).result == "PASS"
    assert check("CPU_ARCHITECTURE", {"architectures": ["arm64"]}).result == "FAIL"
    assert check("STORAGE", {"mb": 500}).result == "PASS"
    assert check("STORAGE", {"mb": 501}).result == "FAIL"
    assert check("GPU", {"models": ["rtx 3060"]}).result == "PASS"


def test_missing_data_is_unknown_not_a_pass() -> None:
    unknown = check("STORAGE", {"mb": 1}, storage_total_mb=None, storage_available_mb=None)
    assert (unknown.result, unknown.actual_value) == ("UNKNOWN", None)
    assert check("STORAGE", {"mb": 2000}, storage_available_mb=None).result == "FAIL"
    assert check("GPU", {"models": ["RTX 4090"]}).result == "UNKNOWN"
    assert check("GPU", {"models": ["RTX 4090"]}, gpu_model=None).result == "UNKNOWN"
    assert check("RAM", {"gigabytes": 4}).result == "UNKNOWN"


def test_expected_value_validation() -> None:
    assert expected_value_error("STORAGE", {"mb": 10}) is None
    for bad in ({}, {"mb": 0}, {"mb": -1}, {"mb": True}, {"mb": "10"}, {"mb": 1, "x": 2}):
        assert expected_value_error("STORAGE", bad), bad
    assert expected_value_error("CPU_ARCHITECTURE", {"architectures": ["mips"]})


def test_overall_status() -> None:
    os_ok = evaluate_os("a", {"a": "SUPPORTED"})
    passed = check("RAM", {"mb": 1})
    failed = check("RAM", {"mb": 99999})
    advisory = check("RAM", {"mb": 99999}, severity="ADVISORY")
    recommended = check("RAM", {"mb": 99999}, kind="RECOMMENDED", severity="ADVISORY")
    assert overall_status([os_ok, passed]) == "COMPATIBLE"
    assert overall_status([os_ok, failed]) == "INCOMPATIBLE"
    assert overall_status([os_ok, advisory]) == "CONDITIONALLY_COMPATIBLE"
    assert overall_status([os_ok, recommended]) == "COMPATIBLE"
    assert overall_status([evaluate_os("a", {}), passed]) == "INDETERMINATE"
    assert overall_status([evaluate_os("a", {"a": "UNSUPPORTED"})]) == "INCOMPATIBLE"
    assert overall_status([evaluate_os("a", {"a": "LIMITED"})]) == "CONDITIONALLY_COMPATIBLE"
