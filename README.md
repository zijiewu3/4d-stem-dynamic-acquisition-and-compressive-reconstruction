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

## Loading an externally downloaded sparse experiment

Large experimental results are distributed separately from this repository.
For example, after downloading
[`test_sparse_220250510_WO3_streamingexample_sparse.pkl`](https://drive.google.com/file/d/12SHIm9h8fIqbv2DLUhQ5FxklfWoIZAFC/view?usp=sharing)
from Google Drive,
keep it in a local directory such as `~/Downloads`; do not add it to Git.

Set up the GUI environment and launch the application from the repository root:

```bash
uv sync --extra all
.venv/bin/stem4d-live-tracker --mode synth --fov 128
```

In the GUI, select **Load Experiment** and choose the downloaded `.pkl` file.
The loader supports legacy experiment files whose acquisition class was saved
from a pre-package script, including the WO3 streaming example above.

Some experiment exports store the image data in optional files next to the
pickle. If they are supplied, keep the following files together, with the same
base name:

```text
<experiment>.pkl
<experiment>_sparse.h5
<experiment>_sparse_convenient.h5
<experiment>_nonsparse.h5
```

The WO3 example stores its sparse CBED records in the pickle itself, so it can
be loaded with the `.pkl` file alone. Its historical export does not contain
the Bright Field, Dark Field, or attention-cluster Tracker histories; the GUI
marks those panels as not recorded. The variation and acquired-position maps
remain available, and the CBED Viewer displays acquired positions while
showing an explanatory message for positions with no recorded CBED.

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
