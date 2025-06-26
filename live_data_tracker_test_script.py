
import sys
import numpy as np
import matplotlib.pyplot as plt  # for plt.get_cmap()

from PyQt6.QtWidgets import (
    QApplication,
    QWidget,
    QLabel,
    QSlider,
    QGridLayout,
    QVBoxLayout,
    QLayout,  # ← Import QLayout for size constraints
)
from PyQt6.QtGui import QImage, QPixmap
from PyQt6.QtCore import Qt


class LiveDataTracker(QWidget):
    """
    A PyQt6 widget that displays eight 2D grayscale or colormapped images
    in a 4×2 grid, each with a title above it. Users can navigate through
    image “frames” with a slider. Each image can have its own colormap.
    The layout is now constrained to be tight on startup.
    """

    def __init__(self, data_model, image_size_inches=2.0, image_configs=None):
        """
        Parameters:
            data_model: An object with these list‐attributes (each list holds
                        2D NumPy arrays, dtype=uint8, indexed by frame number):
                            - bright_field_images
                            - dark_field_images
                            - variation_map_images
                            - acquired_positions_images
                            - inpaint_bright_images
                            - inpaint_dark_images
                            - inpaint_variation_images
                            - attention_cluster_images

            image_size_inches: Physical size (in inches) for each image on screen.

            image_configs: Optional list of 8 dicts, each with:
                {
                    'title': <display name string>,
                    'colormap': <colormap name string, e.g. 'gray', 'viridis', 'jet', etc.>
                }
                If None, defaults are used in the order:
                    Bright Field, Dark Field, Variation Map, Acquired Positions,
                    Inpainted Bright Field, Inpainted Dark Field,
                    Inpainted Variation Map, Attention Cluster
                with sensible default colormaps.
        """
        super().__init__()
        self.data_model = data_model
        self.image_size_inches = image_size_inches

        # Default titles & colormaps if none provided
        if image_configs is None:
            defaults = [
                {"title": "Bright Field", "colormap": "gray"},
                {"title": "Dark Field", "colormap": "gray"},
                {"title": "Variation Map", "colormap": "viridis"},
                {"title": "Acquired Positions", "colormap": "plasma"},
                {"title": "Inpainted Bright Field", "colormap": "gray"},
                {"title": "Inpainted Dark Field", "colormap": "gray"},
                {"title": "Inpainted Variation Map", "colormap": "viridis"},
                {"title": "Attention Cluster", "colormap": "inferno"},
            ]
            self.image_configs = defaults
        else:
            if len(image_configs) != 8:
                raise ValueError("image_configs must be a list of 8 configuration dicts.")
            self.image_configs = image_configs

        self.setWindowTitle("Live Data Tracker")
        self._setup_ui()
        self._connect_signals()

        # Ensure the window is sized tightly around its contents on startup
        self.adjustSize()

    def _setup_ui(self):
        # 1. Determine pixel size from inches × screen DPI
        screen = QApplication.primaryScreen()
        dpi = screen.logicalDotsPerInch()
        px = int(round(dpi * self.image_size_inches))

        # Prepare lists to hold QLabel references
        self.title_labels = []
        self.image_labels = []

        # 2. Create a grid layout (2 rows × 4 columns of containers)
        grid = QGridLayout()
        grid.setSpacing(10)

        # For each of the 8 images, create a container widget (QVBoxLayout):
        #   [ Title QLabel ]
        #   [ Image QLabel ]
        for idx, cfg in enumerate(self.image_configs):
            row = idx // 4
            col = idx % 4

            # Title label
            title_lbl = QLabel(cfg["title"])
            title_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            font = title_lbl.font()
            font.setBold(True)
            title_lbl.setFont(font)
            self.title_labels.append(title_lbl)

            # Image label
            img_lbl = QLabel()
            img_lbl.setFixedSize(px, px)
            img_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            img_lbl.setStyleSheet("background-color: black;")
            self.image_labels.append(img_lbl)

            # Container layout
            container = QWidget()
            vbox = QVBoxLayout()
            vbox.setContentsMargins(0, 0, 0, 0)
            vbox.setSpacing(5)
            vbox.addWidget(title_lbl)
            vbox.addWidget(img_lbl)
            container.setLayout(vbox)

            grid.addWidget(container, row, col)

        # 3. Create a horizontal slider for indexing
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setMinimum(0)
        self.slider.setMaximum(0)  # Will be updated when images arrive

        # 4. Arrange grid + slider in a vertical layout, with a tight size constraint
        vbox_main = QVBoxLayout()
        vbox_main.setContentsMargins(10, 10, 10, 10)
        vbox_main.setSpacing(10)
        vbox_main.addLayout(grid)
        vbox_main.addWidget(self.slider)

        # Enforce a fixed‐size layout so that on startup the window wraps tightly
        vbox_main.setSizeConstraint(QLayout.SizeConstraint.SetFixedSize)

        self.setLayout(vbox_main)

    def _connect_signals(self):
        # When the slider moves, update the displayed frame
        self.slider.valueChanged.connect(self._on_slider_moved)

    def _on_slider_moved(self, index: int):
        """
        Slot connected to slider's valueChanged(int). Displays images at the given index.
        """
        self._display_index(index)

    def _apply_colormap(self, arr: np.ndarray, cmap_name: str) -> QImage:
        """
        Convert a 2D uint8 array to a QImage with the specified matplotlib colormap.
        If cmap_name == 'gray', return a single-channel grayscale QImage.
        Else, apply the colormap to get an RGB QImage.
        """
        height, width = arr.shape
        if cmap_name.lower() == "gray":
            # Direct grayscale: one byte per pixel
            return QImage(arr.data, width, height, width, QImage.Format.Format_Grayscale8)

        # Normalize to [0,1]
        norm_arr = arr.astype(np.float32) / 255.0
        # Use pyplot to get the Colormap object
        cmap = plt.get_cmap(cmap_name)
        rgba = cmap(norm_arr)  # shape: (H, W, 4), dtype=float32

        # Convert to RGB bytes (ignore alpha)
        rgb = np.delete((rgba * 255).astype(np.uint8), 3, axis=2)  # shape: (H, W, 3)

        # Ensure contiguous memory
        if not rgb.flags["C_CONTIGUOUS"]:
            rgb = np.ascontiguousarray(rgb)
        bytes_per_line = 3 * width
        return QImage(rgb.data, width, height, bytes_per_line, QImage.Format.Format_RGB888)

    def _display_index(self, idx: int):
        """
        Given a frame index idx, fetch each of the eight image arrays from data_model
        and render them into the corresponding QLabel with its colormap.
        """
        # Define the eight lists, in the order matching self.image_labels
        lists = [
            self.data_model.bright_field_images,
            self.data_model.dark_field_images,
            self.data_model.variation_map_images,
            self.data_model.acquired_positions_images,
            self.data_model.inpaint_bright_images,
            self.data_model.inpaint_dark_images,
            self.data_model.inpaint_variation_images,
            self.data_model.attention_cluster_images,
        ]

        for lbl, arr_list, cfg in zip(self.image_labels, lists, self.image_configs):
            if 0 <= idx < len(arr_list):
                arr = arr_list[idx]
                if arr is not None and arr.size != 0:
                    # Apply colormap (returns a QImage)
                    img = self._apply_colormap(arr, cfg["colormap"])
                    pix = QPixmap.fromImage(img).scaled(
                        lbl.width(),
                        lbl.height(),
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.FastTransformation,
                    )
                    lbl.setPixmap(pix)
                else:
                    lbl.clear()
            else:
                lbl.clear()

    def update_images(self):
        """
        Call this method from your calculation engine when a new frame has been appended
        to each of the eight image‐lists in data_model. This will:
            1. Update the slider's maximum.
            2. Move the slider to the latest index.
            3. Trigger a repaint of the latest frame.
        """
        length = len(self.data_model.bright_field_images)
        if length <= 0:
            return

        new_max = length - 1
        self.slider.setMaximum(new_max)
        self.slider.setValue(new_max)
        # The valueChanged signal will call _display_index(new_max)


if __name__ == "__main__":
    # Example usage
    import numpy as np
    from PyQt6.QtCore import QTimer

    class DummyDataModel:
        """
        Example stand‐in for your real data model. In practice, replace this class
        with your own, ensuring it has the eight lists of 2D NumPy arrays.
        """
        def __init__(self):
            base = np.zeros((128, 128), dtype=np.uint8)
            self.bright_field_images = [base.copy()]
            self.dark_field_images = [base.copy()]
            self.variation_map_images = [base.copy()]
            self.acquired_positions_images = [base.copy()]
            self.inpaint_bright_images = [base.copy()]
            self.inpaint_dark_images = [base.copy()]
            self.inpaint_variation_images = [base.copy()]
            self.attention_cluster_images = [base.copy()]

        def append_dummy_frame(self):
            """Simulate new frames by adding random noise images."""
            self.bright_field_images.append(np.random.randint(0, 256, (128, 128), dtype=np.uint8))
            self.dark_field_images.append(np.random.randint(0, 256, (128, 128), dtype=np.uint8))
            self.variation_map_images.append(np.random.randint(0, 256, (128, 128), dtype=np.uint8))
            self.acquired_positions_images.append(np.random.randint(0, 256, (128, 128), dtype=np.uint8))
            self.inpaint_bright_images.append(np.random.randint(0, 256, (128, 128), dtype=np.uint8))
            self.inpaint_dark_images.append(np.random.randint(0, 256, (128, 128), dtype=np.uint8))
            self.inpaint_variation_images.append(np.random.randint(0, 256, (128, 128), dtype=np.uint8))
            self.attention_cluster_images.append(np.random.randint(0, 256, (128, 128), dtype=np.uint8))


    app = QApplication(sys.argv)

    # Instantiate your real data model here; using DummyDataModel for demonstration
    model = DummyDataModel()

    # Example custom configurations (override titles or colormaps as desired)
    custom_configs = [
        {"title": "Bright Field",        "colormap": "gray"},
        {"title": "Dark Field",          "colormap": "gray"},
        {"title": "Variation Map",       "colormap": "magma"},
        {"title": "Acquired Positions",  "colormap": "cividis"},
        {"title": "Inpainted Bright",    "colormap": "gray"},
        {"title": "Inpainted Dark",      "colormap": "gray"},
        {"title": "Inpainted Variation", "colormap": "magma"},
        {"title": "Attention Cluster",   "colormap": "inferno"},
    ]

    tracker = LiveDataTracker(
        data_model=model,
        image_size_inches=2.0,
        image_configs=custom_configs
    )
    tracker.show()

    # Simulate appending new frames every 3 seconds
    def add_frame():
        model.append_dummy_frame()
        tracker.update_images()

    timer = QTimer()
    timer.timeout.connect(add_frame)
    timer.start(3000)  # every 3000 ms = 3 seconds

    sys.exit(app.exec())
