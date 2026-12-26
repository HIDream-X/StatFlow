import json, sys, time, ctypes
from ctypes import wintypes
import pandas as pd

class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]
_k32 = ctypes.WinDLL("kernel32"); _psapi = ctypes.WinDLL("psapi")
_k32.GetCurrentProcess.restype = wintypes.HANDLE
_psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESS_MEMORY_COUNTERS), wintypes.DWORD]
def peak_ws():
    p = PROCESS_MEMORY_COUNTERS(); p.cb = ctypes.sizeof(p)
    _psapi.GetProcessMemoryInfo(_k32.GetCurrentProcess(), ctypes.byref(p), p.cb)
    return p.PeakWorkingSetSize

path = sys.argv[1]
mode = sys.argv[2] if len(sys.argv) > 2 else "full"
t0 = time.perf_counter()
if mode == "full":
    df = pd.read_csv(path, engine="c", dtype={"id": "int64", "name": "string", "region": "string", "amount": "int64", "note": "string"}, keep_default_na=False)
    out = {"rows": int(len(df)), "cols": int(df.shape[1]), "sum": int(df["amount"].sum()),
           "min": int(df["amount"].min()), "max": int(df["amount"].max()), "mean": float(df["amount"].mean())}
else:
    rows = 0; total = 0; mn = None; mx = None
    for ch in pd.read_csv(path, engine="c", chunksize=2, dtype={"id": "int64", "name": "string", "region": "string", "amount": "int64", "note": "string"}, keep_default_na=False):
        rows += len(ch); total += int(ch["amount"].sum())
        cmin = int(ch["amount"].min()); cmax = int(ch["amount"].max())
        mn = cmin if mn is None else min(mn, cmin); mx = cmax if mx is None else max(mx, cmax)
    out = {"rows": rows, "cols": 5, "sum": total, "min": mn, "max": mx, "mean": total / rows if rows else None}
out["elapsed_ms"] = (time.perf_counter() - t0) * 1000
out["peak_ws_bytes"] = peak_ws()
out["pandas"] = pd.__version__
out["mode"] = mode
print(json.dumps(out))
