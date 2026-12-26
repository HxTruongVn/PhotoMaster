"""Conservative CPU and history limits for machines with little memory."""

import os


def compact():
    if (os.cpu_count() or 2) <= 4:
        return True
    if os.name == "nt":
        import ctypes

        data = (ctypes.c_uint64 * 8)()
        data[0] = ctypes.sizeof(data)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(data)):
            return data[1] <= 8 * 1024**3 or data[2] < 3 * 1024**3
    return False
