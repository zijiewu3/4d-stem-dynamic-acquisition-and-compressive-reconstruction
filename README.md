# stem4d-dynamic

A packaged toolkit for dynamic sparse acquisition and live tracking in 4D-STEM workflows.

This repository has been refactored into an installable Python package using a src layout and pyproject.toml-based dependency management.

## Package Layout

- src/stem4d_dynamic/model.py
  - Core acquisition model: DynamicAcquisition
- src/stem4d_dynamic/gui.py
  - PyQt-based live tracker GUI
- src/stem4d_dynamic/hardware/acquisition.py
  - Detector + FPGA acquisition orchestration
- src/stem4d_dynamic/hardware/detector.py
  - Detector/filewriter HTTP and HDF5 helpers
- src/stem4d_dynamic/hardware/fpga.py
  - FPGA waveform and beam blanking helpers
- src/stem4d_dynamic/ml/autoencoder.py
  - Optional autoencoder backend
- src/stem4d_dynamic/cli.py
  - Console launcher for the live tracker GUI

## Installation

Base install:

```bash
pip install .
```

Install with GUI and hardware integrations:

```bash
pip install ".[gui,hardware]"
```

Install with all optional features:

```bash
pip install ".[all]"
```

## Quick Start

Launch the GUI from the package script:

```bash
stem4d-live-tracker --mode synth --fov 128
```

Or run the example launcher:

```bash
python examples/run_live_tracker.py
```

## Dependency Model

Dependencies are defined in pyproject.toml and split by capability:

- Core scientific stack: numpy, scipy, scikit-image, scikit-learn, dask, h5py, opencv-python, matplotlib
- GUI extras: PyQt6, pillow, ipython
- Hardware extras: requests, hdf5plugin, pyzmq, lz4, pywin32 (Windows only)
- ML extras: torch, tqdm
- Synthetic data extras: hyperspy

## Runtime Notes

- Hardware-enabled acquisition paths require Windows with LabVIEW COM availability and microscope detector endpoints.
- Importing the package does not initialize FPGA COM; hardware connections are opened lazily when hardware routines are invoked.

## Development

Editable install:

```bash
pip install -e ".[all]"
```

Build distribution artifacts:

```bash
python -m build
```

## Legacy Code

Legacy scripts and exploratory files have been isolated under legacy/ to keep the package surface clean while preserving historical work.
