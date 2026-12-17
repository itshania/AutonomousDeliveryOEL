"""Run each UI comparison in a fresh process without allocation-tracing overhead."""
from concurrent.futures import CancelledError
from dataclasses import dataclass
import multiprocessing
import sys

from src.search import SearchResult, plan_route


@dataclass
class ComparisonResult:
    search: SearchResult
    peak_process_memory_bytes: int | None


def peak_process_memory():
    """OS high-water mark, including interpreter/imports; not Python allocations.

    A fresh worker per search prevents previous algorithms inflating this peak.
    Read after search, so measurement adds no work to the planner's time budget.
    """
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        class Counters(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD)] + [
                (name, ctypes.c_size_t) for name in (
                    "PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage",
                    "QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage",
                    "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage",
                )
            ]

        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        psapi = ctypes.WinDLL("psapi", use_last_error=True)
        kernel.GetCurrentProcess.restype = wintypes.HANDLE
        psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
        psapi.GetProcessMemoryInfo.restype = wintypes.BOOL
        counters = Counters()
        counters.cb = ctypes.sizeof(counters)
        if not psapi.GetProcessMemoryInfo(kernel.GetCurrentProcess(), ctypes.byref(counters), counters.cb):
            return None
        return int(counters.PeakWorkingSetSize)
    try:
        import resource
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return int(peak if sys.platform == "darwin" else peak * 1024)
    except (ImportError, OSError):
        return None


def _worker(sender, problem, algorithm, heuristic, limits):
    try:
        result = plan_route(problem, algorithm=algorithm, heuristic=heuristic,
                            limits=limits, measure_memory=False)
        sender.send(ComparisonResult(result, peak_process_memory()))
    except Exception as error:
        sender.send(RuntimeError(f"{algorithm}: {error}"))
    finally:
        sender.close()


def compare_route(problem, *, algorithm, heuristic, limits, cancelled):
    """Return the same bounded search as Run; cancellation cleans up its worker."""
    if cancelled.is_set():
        raise CancelledError()
    context = multiprocessing.get_context("spawn")
    receiver, sender = context.Pipe(duplex=False)
    process = context.Process(target=_worker, args=(sender, problem, algorithm, heuristic, limits),
                              daemon=True)
    try:
        process.start()
        sender.close()
        while not cancelled.is_set():
            if receiver.poll(0.05):
                try:
                    result = receiver.recv()
                except EOFError as error:
                    raise RuntimeError("Comparison worker exited without a result.") from error
                if isinstance(result, Exception):
                    raise result
                return result
            if not process.is_alive():
                raise RuntimeError(f"Comparison worker exited (code {process.exitcode}).")
        raise CancelledError()
    finally:
        sender.close()
        receiver.close()
        if process.pid is not None:
            process.join(timeout=0.2)
            if process.is_alive():
                process.terminate()
                process.join()
            process.close()
