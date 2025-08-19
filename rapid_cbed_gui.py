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
    QListWidget
)
from PyQt6.QtGui import QImage, QPixmap, QFont, QGuiApplication
from PyQt6.QtCore import Qt, QObject, pyqtSignal, pyqtSlot, QTimer

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
from skimage import exposure
import numpy as np
from sparse_acquisition_dev_script_060225 import dynamic_acquisition, load_from_file
import threading
from gui_util import *
from PyQt6.QtGui import QIntValidator, QDoubleValidator

from rapid_cbed import rapid_cbed



class rapid_cbed_gui(QWidget):
    """
    GUI for rapid CBED acquisition.
    """
    def __init__(self, data_model=None):
        super().__init__()
        if data_model is None:
            data_model = rapid_cbed()
        self.data_model = data_model
        self.setMinimumSize(800, 600)
        self.setWindowTitle("Rapid CBED Acquisition")
        self.overall_layout = QHBoxLayout()
        self.setLayout(self.overall_layout)
        self.left_layout = QVBoxLayout()
        self.right_layout = QVBoxLayout()
        self.overall_layout.addLayout(self.left_layout)
        self.overall_layout.addLayout(self.right_layout)

        self.file_list_layout = QVBoxLayout()
        self.overall_layout.addLayout(self.file_list_layout)
        self.file_list_widget = QListWidget()
        self.file_list_layout.addWidget(self.file_list_widget)
        self.file_list_widget.itemDoubleClicked.connect(lambda: self.load_data_file(self.file_list_widget.currentItem()))




        # Add widgets and layout setup here
        self.init_ui()

    def init_ui(self):
        # Example UI elements
        self.blanking_layout = QHBoxLayout()
        self.left_layout.addLayout(self.blanking_layout)
        self.blanking = QPushButton("Blanking: No")
        self.blanking.setStyleSheet("color: blue; font-weight: bold;")
        self.blanking.setCheckable(True)
        self.blanking.setChecked(False)
        self.blanking.toggled.connect(self.toggle_blanking)
        self.blanking_layout.addWidget(self.blanking)

       
        self.blank_voltage_QLineEdit = QLineEdit(str(self.data_model.blanker_voltage))
        self.blank_voltage_QLineEdit.setFixedWidth(50)

        self.blank_voltage_QLineEdit.textChanged.connect(
            self.update_blank_voltage
        )
        self.blanking_layout.addWidget(self.blank_voltage_QLineEdit)

        haadf_control_label = QLabel("HAADF Controls")
        haadf_control_label.setFont(QFont("Arial", 16, QFont.Weight.Bold))
        self.left_layout.addWidget(haadf_control_label)

        self.haadf_controls = mini_control_panel(self, self.data_model)
        self.left_layout.addWidget(self.haadf_controls)
        self.haadf_controls.add_control(label = 'HAADF dimension',
                                              parameter = 'haadf_dim',
                                              control_widget = QLineEdit(str(self.data_model.haadf_dim)),
                                              row = self.haadf_controls.control_grid.rowCount(),
                                              type = int,
                                              callback = 'text',
                                              show_current = True,
                                              validator = QIntValidator(2, 512))
        self.haadf_controls.add_control(label = 'HAADF exposure time',
                                        parameter= 'haadf_exposure',
                                        control_widget = QLineEdit(str(self.data_model.haadf_exposure)),
                                        row = self.haadf_controls.control_grid.rowCount(),
                                        type = float,
                                        callback = 'text',
                                        show_current = True,
                                        validator = QDoubleValidator(1e-6, 1.0, 8))
        
        self.update_haadf_control_button = QPushButton("Update HAADF Controls")
        self.update_haadf_control_button.clicked.connect(self.haadf_controls.update_all)
        self.left_layout.addWidget(self.update_haadf_control_button)
    


        self.haadf_button = QPushButton("Acquire HAADF")
        self.haadf_button.clicked.connect(self.acquire_haadf)
        self.left_layout.addWidget(self.haadf_button)

        self.haadf_canvas = self.MapWithCursor(self)
        self.haadf_canvas.cursor_released_signal.connect(self._update_cbed_position)
        self.left_layout.addWidget(self.haadf_canvas)

        self.cbed_position_label = QLabel(f"CBED Position: {self.data_model.cbed_position}")
        self.left_layout.addWidget(self.cbed_position_label)

        self.haadf_metadata_label = QLabel("")
        self.left_layout.addWidget(self.haadf_metadata_label)

        self.cbed_button_control_label = QLabel("CBED Controls")
        self.cbed_button_control_label.setFont(QFont("Arial", 16, QFont.Weight.Bold))
        self.right_layout.addWidget(self.cbed_button_control_label)

        self.cbed_controls = mini_control_panel(self, self.data_model)
        self.right_layout.addWidget(self.cbed_controls)
        self.cbed_controls.add_control(label = 'number of exposures',
                                                parameter = 'ntriggers',
                                                control_widget = QLineEdit(str(self.data_model.ntriggers)),
                                                row = self.cbed_controls.control_grid.rowCount(),
                                                type = int,
                                                callback = 'text',
                                                show_current = True,
                                                validator = QIntValidator(1, 10000))
        self.cbed_controls.add_control(label = 'CBED exposure time',
                                                parameter = 'cbed_exposure',
                                                control_widget = QLineEdit(str(self.data_model.cbed_exposure)),
                                                row = self.cbed_controls.control_grid.rowCount(),
                                                type = float,
                                                callback = 'text',
                                                show_current = True,
                                                validator = QDoubleValidator(1e-6, 1.0, 8))
        self.cbed_controls.add_control(label = 'CBED wait time',
                                                parameter = 'cbed_wait',
                                                control_widget = QLineEdit(str(self.data_model.cbed_wait)),
                                                row = self.cbed_controls.control_grid.rowCount(),
                                                type = float,
                                                callback = 'text',
                                                show_current = True,
                                                validator = QDoubleValidator(1e-6, 1.0, 8))
        self.update_cbed_control_button = QPushButton("Update CBED Controls")
        self.update_cbed_control_button.clicked.connect(self.cbed_controls.update_all)
        self.right_layout.addWidget(self.update_cbed_control_button)


        self.cbed_button = QPushButton("Acquire CBED")
        self.cbed_button.clicked.connect(self.data_model.acquire_cbed)
        self.right_layout.addWidget(self.cbed_button)

        self.cbed_canvas = SaveableFigureCanvas(Figure(figsize=(10, 10)))
        self.right_layout.addWidget(self.cbed_canvas)
        self.cbed_canvas.ax = self.cbed_canvas.figure.add_subplot(111)
        self.cbed_canvas.ax.set_title("CBED Image")

        self.slider_layout = QHBoxLayout()
        self.right_layout.addLayout(self.slider_layout)
        self.cbed_slider = QSlider(Qt.Orientation.Horizontal)
        self.cbed_slider.setMinimum(0)
        self.cbed_slider.setMaximum(len(self.data_model.images) - 1)
        self.cbed_slider.setValue(0)
        
        self.slider_layout.addWidget(self.cbed_slider)
        self.slider_label = QLabel(f"{self.cbed_slider.value()+1} / {len(self.data_model.images)}")
        self.slider_layout.addWidget(self.slider_label)

        self.cbed_metadata_label = QLabel("")
        self.right_layout.addWidget(self.cbed_metadata_label)

        self.cbed_slider.valueChanged.connect(lambda: self.update_cbed_image(self.cbed_slider.value()))
        self.update_cbed_image(self.cbed_slider.value())

        self.update_file_list()


        

    def update_file_list(self):
        self.file_list_widget.clear()
        for file_name in self.data_model.data_files.keys():
            self.file_list_widget.addItem(file_name)
    
    def load_data_file(self, item):
        import pickle
        if self.data_model.data_files[item.text()]['type'] == 'HAADF':
            self.data_model.curr_haadf_dict = self.data_model.data_files[item.text()]
            with open(self.data_model.curr_haadf_dict['path'], 'rb') as f:
                haadf = pickle.load(f)['data']
            self.data_model.haadf = haadf
            self.haadf_canvas.redraw()
            if self.data_model.curr_haadf_dict is not None:
                self.haadf_metadata_label.setText(f"{self.data_model.curr_haadf_dict['name']}")

        if self.data_model.data_files[item.text()]['type'] == 'CBED':
            self.data_model.curr_cbed_dict = self.data_model.data_files[item.text()]
            with open(self.data_model.curr_cbed_dict['path'], 'rb') as f:
                cbed = pickle.load(f)['data']
            self.data_model.images = cbed
            self.cbed_slider.setMaximum(len(self.data_model.images) - 1)
            self.cbed_slider.setValue(0)
            self.update_cbed_image(0)

            if self.data_model.curr_cbed_dict is not None:
                self.cbed_metadata_label.setText(f"{self.data_model.curr_cbed_dict['name']}")


        
    def update_cbed_image(self, index):
        if index < 0 or index >= len(self.data_model.images):
            return
        self.cbed_canvas.ax.imshow(contrast_stretch(self.data_model.images[index], 2, 99), cmap='gray')
        self.cbed_canvas.draw_idle()

        self.slider_label.setText(f"{index + 1} / {len(self.data_model.images)}")

    def _update_cbed_position(self):
        self.cbed_position_label.setText(f"CBED Position: {self.data_model.cbed_position}")
    class MapWithCursor(SaveableFigureCanvas):
        cursor_released_signal = pyqtSignal(int, int)  # Signal to emit when cursor is released
        def __init__(self, parent):
            
            self.fig = Figure(figsize=(10,10))
            super().__init__(self.fig)
            self.parent = parent
            self.ax = self.fig.add_subplot(111)

            self.adf_map = None


            self.im = None

            self.redraw()  # Initial draw of the map


            self._press = False
            self.mpl_connect('button_press_event', self.on_press)
            self.mpl_connect('button_release_event', self.on_release)
            self.mpl_connect('motion_notify_event', self.on_motion)

        def redraw(self):
            self.data_model = self.parent.data_model
            self.adf_map = self.data_model.haadf


            #if self.im is None:
            #    self.im = self.ax.imshow(self.adf_map, cmap='gray')
            #else:
            #    self.ax.clear()
            #    self.im.set_data(self.adf_map)
            #    print('adf map shape', self.adf_map.shape)
            self.ax.clear()
            
            self.im = self.ax.imshow(self.adf_map, cmap='gray')

                        
            self.curr_x = self.data_model.cbed_position[0]
            self.curr_y = self.data_model.cbed_position[1]
            


            self.vline = self.ax.axvline(x=self.curr_x, color='red', linestyle='--')
            self.hline = self.ax.axhline(y=self.curr_y, color='red', linestyle='--')
            self.draw_idle()
            #self.parent._update_cbed_position()

        def redraw_without_sync_from_data_model(self):
            self.ax.clear()
            if self.adf_map is not None:
                self.im = self.ax.imshow(self.adf_map, cmap='gray')
            else:
                self.im = None

            self.curr_x = self.data_model.cbed_position[0]
            self.curr_y = self.data_model.cbed_position[1]

            self.vline = self.ax.axvline(x=self.curr_x, color='red', linestyle='--')
            self.hline = self.ax.axhline(y=self.curr_y, color='red', linestyle='--')
            self.draw_idle()
            #self.parent._update_cbed_position()


        def on_press(self, event):
            if event.inaxes != self.ax:
                return
            self._press = True
        
        def on_motion(self, event):
            if not self._press or event.inaxes != self.ax:
                return
            x, y = int(event.xdata), int(event.ydata)
            
            self.vline.set_xdata([x,x])
            self.hline.set_ydata([y,y])
            self.draw_idle()

        def on_release(self, event):
            if self._press:
                self._press = False
                if event.inaxes == self.ax:
                    x, y = int(event.xdata), int(event.ydata)
                    # print(f"Cursor released at: ({x}, {y})")
                    self.curr_x = x
                    self.curr_y = y
                    self.data_model.cbed_position = [int(x), int(y)]
                    self.cursor_released_signal.emit(x, y)  # Emit the signal with cursor coordinates
        

    def acquire_haadf(self):
        try:
            self.data_model.acquire_haadf()
            print("HAADF acquisition complete.")
            self.haadf_canvas.redraw()
            if self.data_model.curr_haadf_dict is not None:
                self.haadf_metadata_label.setText(f"{self.data_model.curr_haadf_dict['name']}")
            self.update_file_list()
            self.file_list_widget.setCurrentRow(self.file_list_widget.count() - 1)  # Select the last item
        except Exception as e:
            print("Error during HAADF acquisition:", e)
            


    def acquire_cbed(self):
        print("Starting CBED acquisition...")
        try:
            self.data_model.acquire_cbed()
            self.cbed_slider.setMaximum(len(self.data_model.images) - 1)
            self.cbed_slider.setValue(0)
            self.update_cbed_image(0)  # Update the first image

            if self.data_model.curr_cbed_dict is not None:
                self.cbed_metadata_label.setText(f"{self.data_model.curr_cbed_dict['name']}")
            self.update_file_list()
            self.file_list_widget.setCurrentRow(self.file_list_widget.count() - 1)  # Select the last item
        except Exception as e:
            print("Error during CBED acquisition:", e)
            traceback.print_exc()
        
        print("CBED acquisition complete.") 

    def toggle_blanking(self):
        """
        Toggle the blanking state and update the button text accordingly.
        """
    
        from FPGA_utils import blank_beam, unblank_beam
        if self.blanking.isChecked():
            blank_beam(self.data_model.blanker_voltage)
            self.blanking.setText("Blanking: Yes")
            self.blanking.setStyleSheet("color: green; font-weight: bold;")
        else:
            unblank_beam()
            self.blanking.setText("Blanking: No")
            self.blanking.setStyleSheet("color: blue; font-weight: bold;")

    def update_blank_voltage(self, text):
        """
        Update the blank voltage based on the text input.
        This method is called when the blank voltage QLineEdit text changes.
        """
        try:
            self.data_model.blanker_voltage = float(text)
            if self.data_model.blanker_voltage < 0:
                print("Blank voltage cannot be negative. Setting to 3.")
                self.data_model.blanker_voltage = 3.0
                self.blank_voltage_QLineEdit.setText(str(self.data_model.blanker_voltage))
                return
            
            print(f"Blank voltage set to: {self.data_model.blanker_voltage} V")
        except ValueError:
            print("Invalid blank voltage value. Please enter a valid number.")