"""RESTCONF client for Cisco IOS-XE operational telemetry."""

from __future__ import annotations

import os
from typing import Any

import requests
import urllib3
from requests.auth import HTTPBasicAuth

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

HOST = os.getenv("CISCO_HOST", "sandbox-iosxe-latest-1.cisco.com")
USERNAME = os.getenv("CISCO_USERNAME", "admin")
PASSWORD = os.getenv("CISCO_PASSWORD", "C1sco12345")
BASE_URL = f"https://{HOST}/restconf/data"
HEADERS = {"Accept": "application/yang-data+json"}

CPU_PATH = "Cisco-IOS-XE-process-cpu-oper:cpu-usage/cpu-utilization"
MEMORY_PATH = "Cisco-IOS-XE-memory-oper:memory-statistics/memory-statistic"
INTERFACES_PATH = "Cisco-IOS-XE-interfaces-oper:interfaces"


def _get(path: str) -> dict[str, Any]:
    response = requests.get(
        f"{BASE_URL}/{path}",
        auth=HTTPBasicAuth(USERNAME, PASSWORD),
        headers=HEADERS,
        verify=False,
        timeout=30,
    )
    response.raise_for_status()
    return response.json()


def _to_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def fetch_cpu_usage() -> dict[str, float]:
    data = _get(CPU_PATH)
    cpu = data.get("Cisco-IOS-XE-process-cpu-oper:cpu-utilization", {})
    return {
        "cpu_five_sec": _to_float(cpu.get("five-seconds")),
        "cpu_one_min": _to_float(cpu.get("one-minute")),
        "cpu_five_min": _to_float(cpu.get("five-minutes")),
    }


def fetch_memory_usage() -> dict[str, float]:
    data = _get(MEMORY_PATH)
    stats = data.get("Cisco-IOS-XE-memory-oper:memory-statistic", [])
    if isinstance(stats, dict):
        stats = [stats]

    processor = next(
        (entry for entry in stats if str(entry.get("name", "")).lower() == "processor"),
        stats[0] if stats else {},
    )

    used = _to_float(processor.get("used-memory"))
    free = _to_float(processor.get("free-memory"))
    total = used + free
    used_pct = (used / total * 100.0) if total > 0 else 0.0

    return {
        "memory_used_bytes": used,
        "memory_free_bytes": free,
        "memory_used_pct": used_pct,
    }


def fetch_interface_status() -> dict[str, Any]:
    data = _get(INTERFACES_PATH)
    interfaces = data.get("Cisco-IOS-XE-interfaces-oper:interfaces", {}).get(
        "interface", []
    )
    if isinstance(interfaces, dict):
        interfaces = [interfaces]

    up_count = 0
    down_count = 0
    rows: list[dict[str, str]] = []

    for iface in interfaces:
        name = str(iface.get("name", "unknown"))
        admin = str(iface.get("admin-status", "unknown"))
        oper = str(iface.get("oper-status", "unknown"))
        is_up = "up" in oper.lower() or "ready" in oper.lower()
        if is_up:
            up_count += 1
        else:
            down_count += 1
        rows.append({"name": name, "admin_status": admin, "oper_status": oper})

    return {
        "interfaces_up": up_count,
        "interfaces_down": down_count,
        "interfaces_total": len(interfaces),
        "interface_details": rows,
    }


def fetch_all_metrics() -> dict[str, Any]:
    """Pull CPU, memory, and interface metrics in one call."""
    metrics: dict[str, Any] = {}
    metrics.update(fetch_cpu_usage())
    metrics.update(fetch_memory_usage())
    metrics.update(fetch_interface_status())
    return metrics


def test_connection() -> tuple[bool, str]:
    try:
        fetch_cpu_usage()
        return True, f"Connected to {HOST}"
    except requests.HTTPError as exc:
        if exc.response is not None and exc.response.status_code == 401:
            return (
                False,
                "Authentication failed (401). DevNet sandboxes may require "
                "reservation credentials. Set CISCO_USERNAME and CISCO_PASSWORD.",
            )
        return False, f"HTTP error: {exc}"
    except requests.RequestException as exc:
        return False, f"Connection error: {exc}"
