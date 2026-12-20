import platform
import socket
from typing import Any

import psutil


def snapshot() -> dict[str, Any]:
    addresses = []
    for interface, entries in psutil.net_if_addrs().items():
        for entry in entries:
            if entry.family == socket.AF_INET and not entry.address.startswith("127."):
                addresses.append({"interface": interface, "address": entry.address})
    result: dict[str, Any] = {
        "platform": platform.platform(),
        "hostname": platform.node(),
        "ip_addresses": addresses,
        "cpu_percent": psutil.cpu_percent(interval=None),
        "memory": {
            "total": psutil.virtual_memory().total,
            "used": psutil.virtual_memory().used,
            "percent": psutil.virtual_memory().percent,
        },
    }
    try:
        import pynvml
        pynvml.nvmlInit()
        devices = []
        for index in range(pynvml.nvmlDeviceGetCount()):
            handle = pynvml.nvmlDeviceGetHandleByIndex(index)
            memory = pynvml.nvmlDeviceGetMemoryInfo(handle)
            utilization = pynvml.nvmlDeviceGetUtilizationRates(handle)
            devices.append({
                "name": pynvml.nvmlDeviceGetName(handle),
                "memory_total": memory.total,
                "memory_used": memory.used,
                "memory_free": memory.free,
                "gpu_utilization": utilization.gpu,
                "memory_utilization": utilization.memory,
                "temperature_c": pynvml.nvmlDeviceGetTemperature(handle, pynvml.NVML_TEMPERATURE_GPU),
            })
        result["gpus"] = devices
        pynvml.nvmlShutdown()
    except Exception as exc:
        result["gpu_error"] = str(exc)
        result["gpus"] = []
    return result
