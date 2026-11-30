"""Size exact search tiles for device memory and the process commit limit on Windows CUDA laptops."""
import ctypes
import os


def graph_tiles(cp, dimensions):
    """Reserve room for score tiles, pinned transfers and temporary arrays during an exact candidate merge."""
    device_free = cp.cuda.runtime.memGetInfo()[0]
    budget = device_free
    if os.name == "nt":
        # MEMORYSTATUSEX layout and process commit headroom. https://learn.microsoft.com/windows/win32/api/sysinfoapi/ns-sysinfoapi-memorystatusex
        class MemoryStatus(ctypes.Structure):
            _fields_ = [("length",ctypes.c_uint32),("load",ctypes.c_uint32)] + [
                (name,ctypes.c_uint64) for name in ("total_physical","free_physical","total_commit","free_commit",
                                                     "total_virtual","free_virtual","reserved")]
        status=MemoryStatus()
        status.length=ctypes.sizeof(status)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            budget=min(device_free, int(.45*min(status.free_physical,status.free_commit)))
    def rows(fraction,maximum):
        return max(256,min(maximum,int(budget*fraction/(12*dimensions))//256*256))
    return rows(.23,49152),rows(.16,32768),1024


def allocation_failure(cp, error):
    """Distinguish allocation failures from computation errors that require investigation."""
    if isinstance(error,MemoryError):
        return True
    return (isinstance(error,cp.cuda.runtime.CUDARuntimeError) and
            any(name in str(error) for name in ("cudaErrorMemoryAllocation","cudaErrorAlreadyMapped"))) or (
                "CUBLAS_STATUS_ALLOC_FAILED" in str(error))
