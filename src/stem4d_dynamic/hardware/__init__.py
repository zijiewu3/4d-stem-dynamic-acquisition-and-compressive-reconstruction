"""Hardware acquisition helpers for FPGA and detector communication."""

from importlib import import_module

__all__ = [
    "acquisition",
    "arm_FPGA",
    "blank_beam",
    "get_fpga_scan",
    "set_VO",
    "set_VO_custom",
    "unblank_beam",
]


def __getattr__(name):
    if name == "acquisition":
        module = import_module(".acquisition", __name__)
        return getattr(module, name)
    if name in {"arm_FPGA", "blank_beam", "get_fpga_scan", "set_VO", "set_VO_custom", "unblank_beam"}:
        module = import_module(".fpga", __name__)
        return getattr(module, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
