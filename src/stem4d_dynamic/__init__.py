"""Core package for dynamic 4D-STEM acquisition and live tracking."""

from importlib import import_module

__all__ = ["DynamicAcquisition", "dynamic_acquisition", "load_from_file", "sparse_sampling_gui"]


def __getattr__(name):
    if name in {"DynamicAcquisition", "dynamic_acquisition", "load_from_file"}:
        module = import_module(".model", __name__)
        return getattr(module, name)
    if name == "sparse_sampling_gui":
        module = import_module(".gui", __name__)
        return getattr(module, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
