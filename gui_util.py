import sys
import numpy as np
import matplotlib.pyplot as plt  # for plt.get_cmap()
import traceback
import cv2

from PyQt6.QtWidgets import (
    QApplication,
    QWidget,
    QLabel,
    QSlider,
    QGridLayout,
    QVBoxLayout, QHBoxLayout,
    QLayout,  # ← Import QLayout for size constraints
    QTabWidget,
    QLineEdit,
    QPushButton, QComboBox,
    QCheckBox, QSpinBox,
    QFileDialog, QMenu,
)
from PyQt6.QtGui import QImage, QPixmap, QFont, QGuiApplication
from PyQt6.QtCore import Qt, QObject, pyqtSignal, pyqtSlot, QTimer

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
from skimage import exposure
import numpy as np
from sparse_acquisition_dev_script_060225 import dynamic_acquisition, load_from_file
import threading
class RangeSelector(QWidget):
    def __init__(self, parent):
        super().__init__()

        self.parent = parent

        self.lower_spin = QSpinBox()
        self.upper_spin = QSpinBox()

        self.lower_spin.setRange(0,99)
        self.upper_spin.setRange(1, 100)

        self.lower_spin.setValue(10)
        self.upper_spin.setValue(90)

        self.lower_spin.valueChanged.connect(self.sync_lower)
        self.upper_spin.valueChanged.connect(self.sync_upper)

        layout = QHBoxLayout()
        layout.addWidget(QLabel("Lower bound:"))
        layout.addWidget(self.lower_spin)
        layout.addWidget(QLabel("Upper bound:"))
        layout.addWidget(self.upper_spin)
        self.setLayout(layout)

    def sync_lower(self, val):
        # Prevent upper from going below lower
        if val > self.upper_spin.value():
            self.upper_spin.setValue(val)

    def sync_upper(self, val):
        # Prevent lower from going above upper
        if val < self.lower_spin.value():
            self.lower_spin.setValue(val)

class RangeSelector_new(QWidget):
    def __init__(self, parent, min, max):
        super().__init__()

        self.parent = parent

        self.lower_spin = QSpinBox()
        self.upper_spin = QSpinBox()

        self.lower_spin.setRange(min,max-1)
        self.upper_spin.setRange(min+1, max)

        self.lower_spin.setValue(min)
        self.upper_spin.setValue(max)

        self.lower_spin.valueChanged.connect(self.sync_lower)
        self.upper_spin.valueChanged.connect(self.sync_upper)

        layout = QHBoxLayout()
        layout.addWidget(QLabel("Lower bound:"))
        layout.addWidget(self.lower_spin)
        layout.addWidget(QLabel("Upper bound:"))
        layout.addWidget(self.upper_spin)
        self.setLayout(layout)

    def sync_lower(self, val):
        # Prevent upper from going below lower
        if val > self.upper_spin.value():
            self.upper_spin.setValue(val)

    def sync_upper(self, val):
        # Prevent lower from going above upper
        if val < self.lower_spin.value():
            self.lower_spin.setValue(val)
    
    def reset_min_max(self, min, max):
        self.lower_spin.setRange(min, max-1)
        self.upper_spin.setRange(min+1, max)
        if self.lower_spin.value() < min:
            self.lower_spin.setValue(min)

        if self.upper_spin.value() > max:
            self.upper_spin.setValue(max)


def contrast_stretch(series,p1,p2, limits_value_type = 'percentile'):
  if series.ndim == 2:
    # If the input is a 2D array, reshape it to 3D with a single channel
    series_reshaped = series.reshape(1, series.shape[0], series.shape[1])
  else:
    # If the input is already 3D, we assume it has a shape like (n_images, height, width)
    series_reshaped = series

  if limits_value_type == 'absolute':
    transformed = np.array([exposure.rescale_intensity(im, (p1, p2)) for im in series_reshaped])

  elif limits_value_type == 'percentile':
    transformed = np.array([exposure.rescale_intensity(im, (np.percentile(im,p1), np.percentile(im,p2))) for im in series_reshaped])
    print(transformed.min(), transformed.max())
  return transformed.reshape(series.shape)

def clear_layout(layout):
    while layout.count():
        item = layout.takeAt(0)
        widget = item.widget()
        if widget is not None:
            widget.deleteLater()
        elif item.layout() is not None:
            clear_layout(item.layout())

def invoke_callback(obj, method_name, *args, **kwargs):
    """
    Invoke a method on an object by name, passing any arguments.
    This is useful for dynamically calling methods in PyQt6.
    """
    method = getattr(obj, method_name, None)
    if callable(method):
        return method(*args, **kwargs)
    else:
        raise AttributeError(f"Method {method_name} not found on {obj.__class__.__name__}")
    
class LineEditPair_int(QWidget):
    def __init__(self, label_text, parent=None):
        super().__init__(parent)
        layout = QHBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)

        self.line_edit0 = QLineEdit()
        self.line_edit1 = QLineEdit()

        layout.addWidget(self.line_edit0)
        layout.addWidget(self.line_edit1)
        self.setLayout(layout)
        self.set_value(label_text)

    def get_value(self):
        return [int(float(self.line_edit0.text())),  int(float(self.line_edit1.text()))]
    def set_value(self, value):
        if isinstance(value, (list, tuple)) and len(value) == 2:
            self.line_edit0.setText(str(value[0]))
            self.line_edit1.setText(str(value[1]))
        else:
            raise ValueError("Value must be a list or tuple of two integers.")
        
class LineEditGroup_int(QWidget):
    def __init__(self, label_text, n_elements):
        super().__init__()
        layout = QHBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)

        self.line_edits = [QLineEdit() for _ in range(n_elements)]

        for line_edit in self.line_edits:
            layout.addWidget(line_edit)

        self.setLayout(layout)
        self.set_value(label_text)
    def get_value(self):
        return [int(float(line_edit.text())) for line_edit in self.line_edits]
    def set_value(self, value):
        if isinstance(value, (list, tuple)) and len(value) == len(self.line_edits):
            for line_edit, val in zip(self.line_edits, value):
                line_edit.setText(str(val))

class checkbox_initialized(QCheckBox):
    def __init__(self, value):
        super().__init__()
        self.setChecked(value)


class mini_control_panel(QWidget):
    def __init__(self, parent=None, data_model=None):
        super().__init__()
        
        self.parent = parent
        if data_model is None:
            self.data_model = self.parent.data_model
        else:
            self.data_model = data_model
        self.control_grid = QGridLayout()
        self.setLayout(self.control_grid)
        self.control_grid.setVerticalSpacing(5)
        self.control_grid.setHorizontalSpacing(20)
        #self.control_grid.setContentsMargins(5, 5, 5, 5)
        self.controls = {}
        self.control_grid.addWidget(QLabel(f"<b>Parameter</b>"), 0, 0)
        self.control_grid.addWidget(QLabel(f"<b>Set to</b>"), 0, 1)
        self.control_grid.addWidget(QLabel(f"<b>Current Value</b>"), 0, 2)
        self.control_grid.setRowStretch(0, 0)

    def add_control(self, label, parameter, control_widget, row, type, callback, show_current = True, validator = None):
        """
        Add a control element to the control panel.
        
        Parameters:
            label: The label for the control.
            parameter: The parameter this control modifies.
            control_widget: The widget that allows user interaction (e.g., slider, button).
            show_current: If True, display the current value of the parameter.
        """
        #row = self.control_grid.rowCount()
        self.control_grid.addWidget(QLabel(label), row, 0)
        self.control_grid.addWidget(control_widget, row, 1)
        if not validator is None:
            control_widget.setValidator(validator)
        if show_current:
            current_value_label = QLabel(str(getattr(self.data_model, parameter)))
            self.control_grid.addWidget(current_value_label, row, 2)
        self.controls[parameter] = {
            'widget': control_widget,
            'label': current_value_label,
            'type': type,
            'callback': callback
        }
        self.control_grid.setRowStretch(row, 0)

    def update_all(self):
        """
        Update all control widgets to reflect the current state of the data model.
        This method can be called to refresh the control panel after changes in the data model.
        """
        
        for parameter, control in self.controls.items():
            try:
                set_value = invoke_callback(control['widget'], control['callback'])
            
                value = control['type'](set_value)
                setattr(self.data_model, parameter, value)
                control['label'].setText(str(getattr(self.data_model, parameter)))
            except ValueError:
                print(f"Invalid value for {parameter}. Expected type {control['type'].__name__}.")
                continue


class CustomComboBox(QComboBox):
    def __init__(self, items, default=None, parent=None):
        super().__init__(parent)

        # Add items to the dropdown
        self.addItems(items)

        # Set default selection if specified
        if default in items:
            self.setCurrentText(default)
        elif items:
            self.setCurrentIndex(-1)  # fallback to first item if no default provided

class SaveableFigureCanvas(FigureCanvas):
    from PyQt6.QtCore import QPoint
    def __init__(self, figure=None, parent=None):
        if figure is None:
            figure = Figure()
        super().__init__(figure)
        self.setParent(parent)

        # Enable custom context menu
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._open_context_menu)

    def _open_context_menu(self, pos: QPoint):
        menu = QMenu(self)
        save_action = menu.addAction("Save Figure As...")
        copy_action = menu.addAction("Copy Figure to Clipboard")
        action = menu.exec(self.mapToGlobal(pos))
        if action == save_action:
            self.save_figure()
        elif action == copy_action:
            self.copy_to_clipboard()

    def _save_figure(self):
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "Save Figure",
            "",
            "PNG Files (*.png);;PDF Files (*.pdf);;All Files (*)"
        )
        if file_path:
            self.figure.savefig(file_path)

    def copy_to_clipboard(self):
        self.draw()  # Ensure the canvas is updated

        # Get pixel size from renderer (cast to int)
        width, height = map(int, self.renderer.get_canvas_width_height())

        # Get RGBA byte buffer
        rgba_bytes = self.buffer_rgba()
        rgba_array = np.frombuffer(rgba_bytes, dtype=np.uint8).reshape((height, width, 4))

        # Make a copy to ensure memory is managed correctly
        rgba_copy = np.copy(rgba_array)

        # Create QImage and copy to clipboard
        bytes_per_line = 4 * width
        qimage = QImage(rgba_copy.data, width, height, bytes_per_line, QImage.Format.Format_RGBA8888)
        pixmap = QPixmap.fromImage(qimage)
        QGuiApplication.clipboard().setPixmap(pixmap)
        print("Figure copied to clipboard.")

def grab_time(format='readable'):
    from datetime import datetime
    if format == 'readable':
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    elif format == 'timestamp':
        return datetime.now().strftime("%Y%m%d_%H%M%S")