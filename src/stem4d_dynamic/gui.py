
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
from .model import DynamicAcquisition, load_from_file
import threading
class RangeSelector(QWidget):
    def __init__(self, parent):
        super().__init__()

        self.parent = parent

        self.lower_spin = QSpinBox()
        self.upper_spin = QSpinBox()

        self.lower_spin.setRange(0,25)
        self.upper_spin.setRange(75, 100)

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


def contrast_stretch(series,p1,p2):
  if series.ndim == 2:
    # If the input is a 2D array, reshape it to 3D with a single channel
    series_reshaped = series.reshape(1, series.shape[0], series.shape[1])
  else:
    # If the input is already 3D, we assume it has a shape like (n_images, height, width)
    series_reshaped = series
  
  transformed = np.array([exposure.rescale_intensity(im, (np.percentile(im,p1), np.percentile(im,p2))) for im in series_reshaped])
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
            self._save_figure()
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


class sparse_sampling_gui(QWidget):
    """
    A base class for sparse sampling GUI components.
    This class can be extended to create specific GUI elements.
    """
    def __init__(self, sparse_acquisition):
        super().__init__()
        self.setWindowTitle("Sparse Sampling GUI")
        self.tabs = QTabWidget()
        self.data_model = sparse_acquisition
        self.cbed_norm_lower = 2
        self.cbed_norm_upper = 99
        
        main_layout = QVBoxLayout()
        main_layout.addWidget(self.tabs)
        self.setLayout(main_layout)

        self.control_tab = control_panel(parent=self)
        self.tabs.addTab(self.control_tab, "Control")

        self.latent_dim = 8
        self.n_clusters = 4
        self.backend_model_name = 'NMF'

        self.training_backend = False
        self.current_backend = None

        self.attr_need_sync = ['cbed_norm_lower', 'cbed_norm_upper', 'latent_dim', 'n_clusters', 'current_backend', 'spectral_type']   
        for attr in self.attr_need_sync:
            self.synchronize_attribute(attr)

        self.vis_tab = LiveDataTracker(parent=self)
        self.tabs.addTab(self.vis_tab, "Tracker")

        self.cbed_tab = CBED_viewer(parent=self)
        self.tabs.addTab(self.cbed_tab, "CBED Viewer")

        self.monitor_tab = LiveMonitor(parent=self)
        self.tabs.addTab(self.monitor_tab, "Live Monitoring")

    
    
    def synchronize_attribute(self, attr):
        if not hasattr(self.data_model, attr):
            setattr(self.data_model, attr, getattr(self, attr))
        else:
            setattr(self, attr, getattr(self.data_model, attr))

    def synchronize_all_attributes(self):  
        """
        Synchronize all attributes that need to be shared between the GUI and the data model.
        This method ensures that both the GUI and the data model have consistent values for shared attributes.
        """
        for attr in self.attr_need_sync:
            self.synchronize_attribute(attr)

    
    class live_monitoring(QObject):
        stop = pyqtSignal()
        error = pyqtSignal(str)
        def __init__(self, parent):
            super().__init__()
            self.parent = parent
        
        def run(self):
            print('Starting live monitoring...')

    


    class live_experiment(QObject):
        
        finished = pyqtSignal()
        iteration_finished = pyqtSignal(int)
        error = pyqtSignal(str)
        def __init__(self, sparse, parent):
            super().__init__()
            self.data_model = sparse
            self.parent = parent
        
        def run(self):
            print('Starting live experiment...')
            import time
            try:
                self.parent.control_tab.blanking.setChecked(True)
                sparse = self.data_model
                sparse.begin_experiment()
                
                sparse.current_step = sparse.initial_step
                while sparse.current_step >= 1:
                    print('step size is ' + str(sparse.current_step))
                    
                    st = time.time()
                    # get new data    
                    pos_list = sparse.get_pow2_pos() # grab full FOV for present step size
                    print('time to make position list:', (time.time() - st)*1000, 'milliseconds')
                    st = time.time()

                    sparse.acquire_data(pos_list, blanker_voltage = self.parent.control_tab.blanker_voltage) # get data for present step size
                    self.parent.control_tab.blanking.setChecked(True)
                    print('time to acquire data:', (time.time() - st)*1000, 'milliseconds')
                    st = time.time()
                    if sparse.spectral_type == 'cbed':
                        sparse.make_VDF(pos_list) # generate virtual images and inpaint them
                        print('time to make virtual detector images:', (time.time() - st)*1000, 'milliseconds')
                    else:
                        sparse.make_eels_VDF(pos_list)
                        print('time to make virtual detector images:', (time.time() - st)*1000, 'milliseconds')
                    #sparse.make_VDF(pos_list) # generate virtual images and inpaint them
                    #print('time to make virtual detector images:', (time.time() - st)*1000, 'milliseconds')

                    #if sparse.take_HAADF:
                    #    fig = plt.figure()
                    #    plt.imshow(sparse.HAADF_history[-1])
                    #    ax = fig.gca()
                    #    ax.set_title('HAADF')
                        
                    # CBED mean(diff) map - updates sparse.last_CBED_diff_map - helps for multiple iterations
                    st = time.time()
                    sparse.quant_acquired_data(sparse.current_step)
                    print('time to quant data:', (time.time() - st)*1000, 'milliseconds')
                    
                    # inpaint unacquired positions
                    st = time.time()
                    absent_positions = sparse.acquired_positions == -1    
                    image_result = sparse.image_inpainting(sparse.last_CBED_diff_map, absent_positions)
                    print('inpaint time:', time.time() - st, 'seconds')
                    
                    # record progress
                    sparse.CBED_diff_history.append(np.copy(sparse.last_CBED_diff_map))
                    sparse.inpaint_CBED_diff_history.append(np.copy(image_result))
                    sparse.acquired_positions_history.append(np.copy(sparse.acquired_positions))
                    sparse.allowed_positions_history.append(np.copy(sparse.allowed_positions))    
                    
                    if sparse.experiment_type == 'synth':
                        time.sleep(3) # Simulate time delay for synthetic experiments


                    # remove least interesting positions
                    labels, forbidden_ind = sparse.cluster_uncertainty(image_result, components=4)
                    sparse.allowed_positions[forbidden_ind] = 0 
                    
                    # forbidden indices are frozen in quant over future rounds but allowed will be updated if existing

                    # update UI
                    # ui_4dstem.update_images()

                    # move to next step level
                    sparse.current_step = int(sparse.current_step/2)
                    self.iteration_finished.emit(sparse.current_step)
                if sparse.take_nonsparse:
                    sparse.take_full_dataset(sparse.FOV[0], blanker_voltage = self.parent.control_tab.blanker_voltage)
                
                print('experiment finished')
                self.finished.emit()
                
            except Exception as e:
                error_msg = traceback.format_exc()

                self.error.emit(error_msg)
                print(f"Error in live experiment: {e}")
                self.finished.emit()
            
    def run_live_experiment(self):
        """
        Start the live experiment in a separate thread.
        This method can be called to begin the live data acquisition process.
        """
        from PyQt6.QtCore import QThread
        self.acquisition_thread = QThread()
        self.experiment = self.live_experiment(self.data_model, parent=self)

        self.experiment.moveToThread(self.acquisition_thread)
        self.acquisition_thread.started.connect(lambda: QTimer.singleShot(0, self.experiment.run))
        self.acquisition_thread.started.connect(lambda: self.control_tab.switch_label_to_yes(self.control_tab.acquiring_label))

        
        self.experiment.iteration_finished.connect(lambda x: self.iteration_update(x))
        self.experiment.error.connect(lambda msg: print(f"Error: {msg}"))
        
        self.experiment.finished.connect(self.acquisition_thread.quit)
        self.acquisition_thread.finished.connect(self.experiment.deleteLater)
        self.acquisition_thread.finished.connect(self.acquisition_thread.deleteLater)
        self.acquisition_thread.finished.connect(lambda: self.control_tab.switch_label_to_no(self.control_tab.acquiring_label))

        # Start the experiment in a new thread
        print('spawnig acquisition thread...')
        self.acquisition_thread.start()


    def train_backend_wrapper(self):
        """
        Wrapper for the backend training method.
        This method can be called to start the training process in a separate thread.
        """
        from PyQt6.QtCore import QThread
        self.backend_thread = QThread()
        self.backend = self.train_backend(parent=self, model_name=self.backend_model_name)

        self.backend.moveToThread(self.backend_thread)
        
        self.backend_thread.started.connect(lambda: QTimer.singleShot(0, self.backend.run))
        self.backend_thread.started.connect(lambda: self.control_tab.switch_label_to_yes(self.control_tab.training_label))
        self.backend.error.connect(lambda msg: print(f"Error: {msg}"))
        self.backend.finished.connect(self.backend_thread.quit)
        self.backend_thread.finished.connect(self.backend.deleteLater)
        self.backend_thread.finished.connect(self.backend_thread.deleteLater)
        self.backend_thread.finished.connect(lambda: self.control_tab.switch_label_to_no(self.control_tab.training_label))

        # Start the backend training in a new thread
        print('starting backend training...')
        self.backend_thread.start()

    def cluster_cbeds(self):
        if not hasattr(self.data_model, 'embedding'):
            print("No embedding found. Please train the backend first.")
            return
        from sklearn.cluster import KMeans
        from sklearn.decomposition import PCA
        #normalize the embedded data 
        all_acquired_keys = np.array(list(self.data_model.embedding.keys()))
        embedded = np.array([self.data_model.embedding[tuple(k)] for k in all_acquired_keys])
        embedded_norm = (embedded - embedded.min(axis=0)) / (embedded.max(axis=0) - embedded.min(axis=0))

        kmeans = KMeans(n_clusters=self.n_clusters, random_state=42)
        kmeans.fit(embedded_norm)
        self.data_model.clustering_labels = np.zeros(self.data_model.FOV, dtype=int)
        for i, key in enumerate(all_acquired_keys):
            self.data_model.clustering_labels[tuple(key)] = int(kmeans.labels_[i]+1) # +1 to avoid zero cluster label
        if self.cbed_tab.canvas.plot_cbed_clusters:
            self.cbed_tab.canvas.redraw()  # Redraw the HAADF map with new clusters



    def iteration_update(self, current_step):
        self.vis_tab.update_images()
        self.vis_tab._display_index(self.vis_tab.slider.value())  # Refresh the displayed images

        self.cbed_tab.canvas.redraw()  # Redraw the HAADF map

    class train_backend(QObject):
        finished = pyqtSignal()
        error = pyqtSignal(str)
        def __init__(self, parent, model_name):
            super().__init__()
            self.parent = parent
            self.data_model = self.parent.data_model
            self.model_name = model_name
        def actual_run(self):
            if self.data_model.spectral_type == 'eels' and self.model_name == 'autoencoder':
                print("Autoencoder is not supported for EELS data. Please use NMF or another model.")
                return
        
            from scipy.spatial import cKDTree
            from scipy.interpolate import RBFInterpolator
            import time
            
            if np.sum(self.data_model.acquired_positions == 1) <= 100:
                raise ValueError("Not enough data acquired to train the backend. Please acquire more data before training.")

            self.parent.training_backend = True
            all_acquired_cbeds = np.array([v['data'] for v in self.data_model.convenient_dataset.values()])
            all_acquired_keys = np.array(list(self.data_model.convenient_dataset.keys()))
            self.tree = cKDTree(all_acquired_keys)
            if self.data_model.spectral_type == 'cbed':
                all_acquired_cbeds_transformed = contrast_stretch(all_acquired_cbeds, self.data_model.cbed_norm_lower, self.data_model.cbed_norm_upper)
            elif self.data_model.spectral_type == 'eels':
                all_acquired_cbeds_transformed = np.log10(all_acquired_cbeds + 1)  # log transform for EELS data
            all_acquired_cbeds_transformed = (all_acquired_cbeds_transformed-all_acquired_cbeds_transformed.min())/(all_acquired_cbeds_transformed.max()-all_acquired_cbeds_transformed.min())


            if self.model_name == 'NMF':
                from sklearn.decomposition import NMF
                self.training_model = NMF(n_components=self.parent.latent_dim, init='nndsvda', random_state=42, max_iter=200, verbose=1)
                embedded = self.training_model.fit_transform(all_acquired_cbeds_transformed.reshape(all_acquired_cbeds_transformed.shape[0], -1))
                                                            
            elif self.model_name == 'autoencoder':
                from .ml.autoencoder import train_autoencoder, encode_all, decode_all
                all_acquired_cbeds_transformed = np.array([cv2.resize(img, (128, 128), interpolation=cv2.INTER_LINEAR) for img in all_acquired_cbeds_transformed])
                self.training_model = train_autoencoder(all_acquired_cbeds_transformed, self.parent.latent_dim, early_stop_criterion=0.99)
                embedded = encode_all(all_acquired_cbeds_transformed, self.training_model)
            
            self.data_model.embedding = {tuple(list(all_acquired_keys[ki])): embedded[ki] for ki in range(len(all_acquired_keys))}
            # do a quick pca and clustering on the embedded data

            #self.embedding = {all_acquired_keys[ki]:embedded[ki] for ki in range(len(all_acquired_keys))}

            X = list(np.ndindex(tuple(self.data_model.FOV)))  # positions
            y = embedded # vector-valued output
            

            loo_preds = []
            start = time.time()
            for i in range(len(X)):
                
            # Find k+1 neighbors because it includes the point itself
                dists, idxs = self.tree.query(X[i], k=21)
                if np.array_equal(all_acquired_keys[idxs[0]], X[i]):
                    loo_preds.append(y[idxs[0]])  # If the point itself is the closest, use its own embedding
                else:
                    
                    neighbors = all_acquired_keys[idxs]
                    y_neighbors = y[idxs]

                    # Fit a small local interpolator
                    interp = RBFInterpolator(neighbors, y_neighbors, kernel='thin_plate_spline')
                    loo_preds.append(interp(X[i:i+1]).flatten())
            print(time.time()-start)
            print('loo prediction shape', np.array(loo_preds).shape)
            loo_preds = np.array(loo_preds)
            if self.model_name == 'NMF':
                self.predictions = loo_preds @ self.training_model.components_
                self.predictions = self.predictions.reshape(-1, all_acquired_cbeds[0].shape[-2], all_acquired_cbeds[0].shape[-1])    
            if self.model_name == 'autoencoder':
                self.predictions = decode_all(loo_preds, self.training_model)
            print('predictions shape', self.predictions.shape)
            self.data_model.impainted_cbeds = {}
            for ki, k in enumerate(X):
                self.data_model.impainted_cbeds[(k[0], k[1])] = self.predictions[ki]

            # turn off the flags
            self.parent.training_backend = False
            self.parent.current_backend = self.training_model
            self.data_model.current_backend = self.training_model

        def run(self):
            try:
                self.actual_run()
                print('Backend training finished successfully.')
            except Exception as e:
                error_msg = traceback.format_exc()
                self.error.emit(error_msg)
                print(f"Error in training backend: {e}")
            self.finished.emit()

            

    def _save(self):
        from PyQt6.QtWidgets import QFileDialog
        file_path, _ = QFileDialog.getSaveFileName(
        self,
        "save data",
        "",
        "All Files (*)"
    )

        # If the user selected a path
        if file_path:
            # Make sure the tab is updated/rendered
            self.data_model.save_to_file(file_path)

    def launch_debug_console(self):
        from IPython.terminal.embed import InteractiveShellEmbed
        """
        Launch an embedded IPython console with access to self and its attributes.
        """
        # Local context can include `self`, or anything else
        local_ns = {
            "self": self,
            "sparse": self.data_model
        }

        shell = InteractiveShellEmbed(banner1="🔍 Embedded IPython Console\nType `self` (for GUI object) or `sparse` (for acquisition object) to explore.")
        shell(local_ns=local_ns)

    def set_backend(self, backend_name):
        """
        Set the backend for the sparse acquisition.
        This method can be called to change the backend model.
        """
        self.backend_model_name = backend_name
        print(f"Backend set to: {self.backend_model_name}")
    
    def set_latent_dim(self, latent_dim):
        """
        Set the latent dimension for the backend model.
        This method can be called to change the latent dimension.
        """
        self.latent_dim = latent_dim
        print(f"Latent dimension set to: {self.latent_dim}")

    def load_experiment_dialog(self):
        """
        Open a dialog to load an experiment.
        This method can be called to load a previously saved experiment.
        """
        from PyQt6.QtWidgets import QFileDialog
        file_path, _ = QFileDialog.getOpenFileName(
                    self,
                    "Load Experiment pkl",
                    "",
                    "Pickle Files (*.pkl)"
                )

        # If the user selected a path
        if file_path:
            filename_base = file_path[:-4]  # Remove the .pkl extension
            flags, data = load_from_file(filename_base)
            if flags['Class']['Exists']:
                self.data_model = data['object']
            else:
                print("No valid data found in the file. Please check the file format.")
                return
            if flags['sparse']['Exists']:
                self.data_model.exp_dataset = data['sparse']
            if flags['sparse_convenient']['Exists']:
                self.data_model.convenient_dataset = data['sparse_convenient']
            if flags['nonsparse']['Exists']:
                self.data_model.nonsparse_data = data['nonsparse']
            
            
            self.vis_tab.update_images()
            self.cbed_tab.canvas.redraw()  # Redraw the HAADF map
            self.control_tab.render_control_grid()  # Refresh the control grid

            for attr in self.attr_need_sync:
                self.synchronize_attribute(attr)
            

            print(f"Experiment loaded from: {filename_base}")


class LiveMonitor(QWidget):
    
    def __init__(self, parent):
        super().__init__(parent)
        self.parent = parent
        self.setWindowTitle("Live Monitor")
        self.layout = QVBoxLayout()
        self.setLayout(self.layout)
        self.start_button = QPushButton("Start Live Monitoring")
        self.start_button.setCheckable(True)
        self.start_button.setChecked(False)

        self.layout.addWidget(self.start_button)

        self.figure = plt.figure(figsize=(10, 6))
        self.ax = self.figure.add_subplot(111)
        self.plot_obj = self.ax.imshow(np.zeros((512, 1028)), cmap=plt.get_cmap('gray'), animated=True)

        self.figure_canvas = SaveableFigureCanvas(self.figure, parent=self)
        self.layout.addWidget(self.figure_canvas)
        
        self.images = [None]
        self.thread = None
        self.stop_event = threading.Event()

        self.start_button.toggled.connect(self.toggle_monitoring)

        self.timer = QTimer()
        self.timer.timeout.connect(self.update_plot)
        self.timer.start(100)  # Update every 100 ms

    def toggle_monitoring(self):
        """
        Toggle the live monitoring state.
        If the button is checked, start monitoring; if unchecked, stop monitoring.
        """
        if self.start_button.isChecked():
            self.start_button.setText("Stop Live Monitoring")
            self.start_button.setStyleSheet("color: red; font-weight: bold;")
            self.stop_event.clear()
            self.thread = threading.Thread(target=self.monitoring_loop)
            self.thread.start()
        else:
            self.start_button.setText("Start Live Monitoring")
            self.start_button.setStyleSheet("color: green; font-weight: bold;")
            self.stop_event.set()
            if self.thread is not None:
                self.thread.join()

    def monitoring_loop(self):
        import win32com
        import os
        import time
        from PIL import Image
        from io import BytesIO
        import requests
        
        app_name        = "PyScanner01.Application"
        VI_path         = "C:\\FPGA\\PyScanner_FPGA_6124_01\\PyScanner_FPGA_6124_01.exe\\FPGA PyScanner\\FPGA_PyScanner_01.vi"   # was: 06052023
        exe_path        = "C:\\FPGA\\PyScanner_FPGA_6124_01\\PyScanner_FPGA_6124_01.exe"	
        response = requests.put('http://10.42.41.10/detector/api/1.8.0/config/trigger_mode', json={"value": "exte"})
        response = requests.put('http://10.42.41.10/detector/api/1.8.0/config/count_time', json = {'value': 0.09})
        response = requests.put('http://10.42.41.10/detector/api/1.8.0/config/frame_time', json = {'value': 0.1})
        response = requests.put('http://10.42.41.10/detector/api/1.8.0/config/ntrigger', json = {'value': 1000000000})
        response = requests.put('http://10.42.41.10/detector/api/1.8.0/command/arm', json={})
        
        #FPGAscan        = labview_og.getvireference(VI_path)
        #scan_window = live_library_items(api, '4DSTEM_dynamic', window, dim)
        #fpga = FPGA_control(FPGAscan, interactive, api, stem_controller)
        try:
            labview_og = win32com.client.Dispatch(app_name)
        except Exception as e:
            # exe_path = 'E:\\FPGA 04192023\\STEM FPGA\\builds\\BEPyAE.exe' # this is not called pyscanner, but still *opens* pyscanner (in addition to the BEPs ui) # og C:\\Users\\sjz\\Dropbox (ORNL)\\0 FPGA PyScanner\\FPGA PyScanner 120222 01\\builds\\PyScanner_01.exe'
            os.startfile(exe_path)
            time.sleep(5) # Why?
            labview_og = win32com.client.Dispatch(app_name)
        # labview_og      = win32com.client.Dispatch(app_name)

        FPGAscan        = labview_og.getvireference(VI_path)
        FPGAscan.setcontrolvalue('set_AO2_V', 0) 

        response = requests.put('http://10.42.41.10/monitor/api/1.8.0/config/mode', json={"value": "enabled"})
        while not self.stop_event.is_set():
            tic = time.time() 
            FPGAscan.setcontrolvalue('set_AO2_V', 3.3) 
            FPGAscan.setcontrolvalue('do_set_output_val', 1)
            while (FPGAscan.getcontrolvalue('do_set_output_val')==1):
                time.sleep(0.0001)
            toc = time.time()
            #print(f'Time taken to blank beam: {time.time() - tic} seconds')
            FPGAscan.setcontrolvalue('set_AO2_V', 0) 
            FPGAscan.setcontrolvalue('do_set_output_val', 1)
            while (FPGAscan.getcontrolvalue('do_set_output_val')==1):
                time.sleep(0.0001)
            try:
                image = requests.get('http://10.42.41.10/monitor/api/1.8.0/images/monitor')
                img = Image.open(BytesIO(image.content))
                img_array = np.array(img)
                self.images[0] = img_array
                
            except Exception as e:
                print('Error fetching image:', e)
        response = requests.put('http://10.42.41.10/monitor/api/1.8.0/config/mode', json={"value": "disabled"})
        FPGAscan.setcontrolvalue('set_AO2_V', 0)


    def update_plot(self):
        """
        Update the plot with the latest image data.
        This method is called periodically to refresh the displayed image.
        """
        if self.images[0] is not None:
            self.plot_obj.set_data(self.images[0][:,::-1])
            self.plot_obj.autoscale()
            self.figure.canvas.draw_idle()

    def closeEvent(self, a0):
        self.timer.stop()
        self.stop_event.set()
        a0.accept()  # Accept the close event to close the widget
        return super().closeEvent(a0)


class control_panel(QWidget):
    def __init__(self, parent=None):
        super().__init__()
        self.setWindowTitle("Control Panel")
        
        self.parent = parent
        self.data_model = self.parent.data_model
        layout = QVBoxLayout()

        self.status_labels_layout = QHBoxLayout()
        layout.addLayout(self.status_labels_layout)

        self.acquiring_label = QLabel("Acquiring data: No")
        self.acquiring_label.setStyleSheet("color: blue; font-weight: bold;")
        self.status_labels_layout.addWidget(self.acquiring_label)

  

        self.training_label = QLabel("Training backend: No")
        self.training_label.setStyleSheet("color: blue; font-weight: bold;")
        self.status_labels_layout.addWidget(self.training_label)

        self.blanking = QPushButton("Blanking: No")
        self.blanking.setStyleSheet("color: blue; font-weight: bold;")
        self.blanking.setCheckable(True)
        self.blanking.setChecked(False)
        self.blanking.toggled.connect(self.toggle_blanking)
        self.status_labels_layout.addWidget(self.blanking)

        self.blanker_voltage = 3.0
        self.blank_voltage_QLineEdit = QLineEdit(str(self.blanker_voltage))
        self.blank_voltage_QLineEdit.setFixedWidth(50)

        self.blank_voltage_QLineEdit.textChanged.connect(
            self.update_blank_voltage
        )
        self.status_labels_layout.addWidget(self.blank_voltage_QLineEdit)

        #self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        
        # Add control elements here, e.g., buttons, sliders, etc.
        # This is a placeholder for future control panel features.
        self.control_grid = QGridLayout()
        self.control_grid.setVerticalSpacing(5)
        self.control_grid.setHorizontalSpacing(20)
        #self.control_grid.setContentsMargins(5, 5, 5, 5)
        self.controls = {}
        layout.addLayout(self.control_grid)
        self.render_control_grid()
        update_button = QPushButton("Update All Controls")
        update_button.clicked.connect(self.update_all)
        layout.addWidget(update_button)
        
        load_button = QPushButton("Load Experiment")
        load_button.clicked.connect(self.parent.load_experiment_dialog)
        layout.addWidget(load_button)
        
        run_botton = QPushButton("Run Live Experiment")
        run_botton.clicked.connect(self.parent.run_live_experiment)
        layout.addWidget(run_botton)

        save_button = QPushButton("Save Data")
        save_button.clicked.connect(self.parent._save)
        layout.addWidget(save_button)

        debug_button = QPushButton("Launch Debug Console")
        debug_button.clicked.connect(self.parent.launch_debug_console)
        layout.addWidget(debug_button)
        self.setLayout(layout)
    
    def toggle_blanking(self):
        """
        Toggle the blanking state and update the button text accordingly.
        """
        if self.parent.data_model.experiment_type == 'synth':
            print("Blanking is not available for synthetic experiments.")
            return
        from .hardware.fpga import blank_beam, unblank_beam
        if self.blanking.isChecked():
            blank_beam(self.blanker_voltage)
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
            self.blanker_voltage = float(text)
            if self.blanker_voltage < 0:
                print("Blank voltage cannot be negative. Setting to 3.")
                self.blanker_voltage = 3.0
                self.blank_voltage_QLineEdit.setText(str(self.blanker_voltage))
                return
            
            print(f"Blank voltage set to: {self.blanker_voltage} V")
        except ValueError:
            print("Invalid blank voltage value. Please enter a valid number.")


    def switch_label_to_yes(self, label):
        current_string = label.text()
        current_string = current_string.replace("No", "Yes")
        label.setText(current_string)
        label.setStyleSheet("color: green; font-weight: bold;")
        print(f"Label switched to: {current_string}")

    def switch_label_to_no(self, label):
        current_string = label.text()
        current_string = current_string.replace("Yes", "No")
        label.setText(current_string)
        label.setStyleSheet("color: blue; font-weight: bold;")

    def render_control_grid(self):
        self.data_model = self.parent.data_model
        clear_layout(self.control_grid)  # Clear any existing controls

        self.control_grid.addWidget(QLabel(f"<b>Parameter</b>"), 0, 0)
        self.control_grid.addWidget(QLabel(f"<b>Set to</b>"), 0, 1)
        self.control_grid.addWidget(QLabel(f"<b>Current Value</b>"), 0, 2)
        self.control_grid.setRowStretch(0, 0)

        self.add_control(label = 'spectral type',
                         parameter = 'spectral_type',
                         control_widget = CustomComboBox(
                             items = ['cbed', 'eels'],
                             default = self.data_model.spectral_type
                         ),
                         row = self.control_grid.rowCount(),
                         type = str,
                         callback = 'currentText',
                         show_current = True
                        )

        

        self.add_control(label = 'haadf_exposure_time [s]', 
                         parameter = 'haadf_exposure_time',
                         control_widget = QLineEdit(str(self.data_model.haadf_exposure_time)),
                         row = self.control_grid.rowCount(),
                         type = float,
                         callback = 'text',
                         show_current = True
                         )
        
        self.add_control(label = 'haadf_FOV (px)', 
                         parameter = 'haadf_FOV',
                         control_widget = LineEditPair_int(self.data_model.haadf_FOV),
                         row = self.control_grid.rowCount(),
                         type = list,
                         callback = 'get_value',
                         show_current = True
                         )
        self.add_control(label = 'cbed_exposure_time [s]',
                         parameter = 'cbed_exposure_time',
                         control_widget = QLineEdit(str(self.data_model.cbed_exposure_time)),
                         row = self.control_grid.rowCount(),
                         type = float,
                         callback = 'text',
                         show_current = True
                        )
        self.add_control(label = 'initial_step (px)',
                         parameter = 'initial_step',
                         control_widget = QLineEdit(str(self.data_model.initial_step)),
                         row = self.control_grid.rowCount(),
                         type = int,
                         callback = 'text',
                         show_current = True
                        )
        self.add_control(label = 'adjust_clustering_results',
                         parameter = 'adjust_clustering_results',
                         control_widget = QLineEdit(str(self.data_model.adjust_clustering_results)),
                         row = self.control_grid.rowCount(),
                         type = int,
                         callback = 'text',
                         show_current = True
        )
        self.add_control(label = 'FOV (px)',
                         parameter = 'FOV',
                         control_widget = LineEditPair_int(self.data_model.FOV),
                         row = self.control_grid.rowCount(),
                         type = list,
                         callback = 'get_value',
                         show_current = True
        )
        self.add_control(label = 'plot',
                         parameter= 'plot',
                         control_widget =checkbox_initialized(self.data_model.plot),
                         row = self.control_grid.rowCount(),
                         type = bool,
                         callback = 'isChecked',
                         show_current = True
                         )
        self.add_control(label = 'make_convenient_dataset',
                         parameter = 'make_convenient_dataset',
                         control_widget = checkbox_initialized(self.data_model.make_convenient_dataset),
                         row = self.control_grid.rowCount(),
                         type = bool,
                         callback = 'isChecked',
                         show_current = True
        )
        self.add_control(label = 'make_convenient_fft',
                         parameter = 'make_convenient_fft',
                         control_widget = checkbox_initialized(self.data_model.make_convenient_fft),
                         row = self.control_grid.rowCount(),
                         type = bool,
                         callback = 'isChecked',
                         show_current = True
        )
        self.add_control(label = 'crop_detector',
                         parameter = 'crop_detector',
                         control_widget = LineEditGroup_int(self.data_model.crop_detector, 4),
                         row = self.control_grid.rowCount(),
                         type = list,
                         callback = 'get_value',
                         show_current = True
        )
        self.add_control(label = 'rescale_detector',
                         parameter = 'rescale_detector',
                         control_widget = LineEditGroup_int(self.data_model.rescale_detector, 2),
                         row = self.control_grid.rowCount(),
                         type = list,
                         callback = 'get_value',
                         show_current = True
                        )
        self.add_control(label = 'quant_method',
                         parameter = 'quant_method',
                         control_widget = CustomComboBox(
                         items = ['cbed_abs_diff',
                                  'cbed_log_diff',
                                  'cepstral_abs_diff',
                                   'predict_inter_diff',
                                    'predict_gpr_diff',
                                    'eels_gaussian_fit',
                                    'eels_background_slope',
                                    'eels_center_of_mass',
                                      'orphan'],
                                default = self.data_model.quant_method
                            
                         ),
                         row = self.control_grid.rowCount(),
                         type = str,
                         callback = 'currentText',
                         )
        self.add_control(label = 'quant_source',
                         parameter = 'quant_source',
                         control_widget = CustomComboBox(
                             items = ['exp','conv'],
                             default = self.data_model.quant_source
                         ),
                         row = self.control_grid.rowCount(),
                         type = str,
                         callback = 'currentText',
                         show_current = True
                        )
        self.add_control(label = 'take_HAADF',
                        parameter = 'take_HAADF',
                        control_widget = checkbox_initialized(self.data_model.take_HAADF),
                        row = self.control_grid.rowCount(),
                        type = bool,
                        callback = 'isChecked',
                        show_current = True
                        )
        self.add_control(label = 'take_nonsparse',
                         parameter = 'take_nonsparse',
                         control_widget = checkbox_initialized(self.data_model.take_nonsparse),
                         row = self.control_grid.rowCount(),
                         type = bool,
                         callback = 'isChecked',
                         show_current = True
        )
        self.add_control(label = 'BF_range (px)',
                         parameter = 'BF_range',
                         control_widget = LineEditGroup_int(self.data_model.BF_range, 2),
                         row = self.control_grid.rowCount(),
                         type = list,
                         callback = 'get_value',
                         show_current = True
        )
        self.add_control(label = 'ADF_range (px)',
                         parameter = 'ADF_range',
                         control_widget = LineEditGroup_int(self.data_model.ADF_range, 2),
                         row = self.control_grid.rowCount(),
                         type = list,
                         callback = 'get_value',
                         show_current = True
            )
        self.add_control(label = 'VDF_source',
                         parameter = 'VDF_source',
                         control_widget = CustomComboBox(
                            items = ['conv','exp'],
                            default = self.data_model.VDF_source
                         ),
                         row = self.control_grid.rowCount(),
                         type = str,
                         callback = 'currentText',
                         show_current = True
                         )
        self.add_control(label = 'experiment_type',
                         parameter = 'experiment_type',
                         control_widget = CustomComboBox(
                             items = ['synth', 'experiments'],
                             default = self.data_model.experiment_type
                         ),
                         row = self.control_grid.rowCount(),
                         type = str,
                         callback = 'currentText',
                         show_current = True
        )

        self.add_control(label = 'eels_dispersion (eV/channel)',
                         parameter = 'eels_dispersion',
                         control_widget = QLineEdit(str(self.data_model.eels_dispersion)),
                            row = self.control_grid.rowCount(),
                            type = float,
                            callback = 'text',
                            show_current = True
                        )   
        self.add_control(label = 'eels_offset',
                         parameter= 'eels_offset',
                         control_widget = QLineEdit(str(self.data_model.eels_offset)),
                            row = self.control_grid.rowCount(),
                            type = float,
                            callback = 'text',
                            show_current = True
                        )
        
            


#        for i in range(self.control_grid.rowCount()):
#            self.control_grid.setRowStretch(i, 0)
        
        
    
    def add_control(self, label, parameter, control_widget, row, type, callback, show_current = True):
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
        self.data_model = self.parent.data_model  # Ensure we have the latest data model reference
        for parameter, control in self.controls.items():
            try:
                set_value = invoke_callback(control['widget'], control['callback'])
            
                value = control['type'](set_value)
                setattr(self.data_model, parameter, value)
                control['label'].setText(str(getattr(self.data_model, parameter)))
            except ValueError:
                print(f"Invalid value for {parameter}. Expected type {control['type'].__name__}.")
                continue
    


class LiveDataTracker(QWidget):
    """
    A PyQt6 widget that displays eight 2D grayscale or colormapped images
    in a 4×2 grid, each with a title above it. Users can navigate through
    image “frames” with a slider. Each image can have its own colormap.
    The layout is now constrained to be tight on startup.
    """

    def __init__(self, parent, image_size_inches=2.0, image_configs=None):
        """
        Parameters:
            sparse_acquisition: the sparse acquisition object this widget will observe.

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
        self.parent = parent
        self.data_model = self.parent.data_model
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
        self.update_images()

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
            title_lbl = cfg["title"]

            # Image label
            img_label = Figure()
            img_canvas = SaveableFigureCanvas(img_label)
            
            self.image_labels.append(img_label)

            # Container layout
            

            grid.addWidget(img_canvas, row, col)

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
        #vbox_main.setSizeConstraint(QLayout.SizeConstraint.SetFixedSize)

        self.setLayout(vbox_main)

    def _connect_signals(self):
        # When the slider moves, update the displayed frame
        self.slider.sliderReleased.connect(lambda: self._on_slider_moved(self.slider.value()))

    def _on_slider_moved(self, index: int):
        """
        Slot connected to slider's valueChanged(int). Displays images at the given index.
        """
        self._display_index(index)

    def _apply_colormap(self, arr: np.ndarray, cmap_name: str) -> QImage:
        """
        Convert a 2D array to a QImage with the specified matplotlib colormap.
        If cmap_name == 'gray', return a single-channel grayscale QImage.
        Else, apply the colormap to get an RGB QImage.
        """
        height, width = arr.shape

        # Normalize to uint8 datatype, assume incoming datatype varies and need to maximize colormap palette
        with np.errstate(divide='ignore', invalid='ignore'): # divide by zero error doesn't actually affect anything important
            norm_arr = (arr.astype(np.float32) - arr.min())/(arr.max()-arr.min())  # between 0 and 1
            arr_uint8 = (norm_arr*255).astype(np.uint8)
        
        if cmap_name.lower() == "gray":
            # Direct grayscale: one byte per pixel
            return QImage(arr_uint8.data, width, height, width, QImage.Format.Format_Grayscale8)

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
            'BF_images',
            'ADF_images',
            'CBED_diff_history',    
            'acquired_positions_history',
            'inpaint_BF_images',
            'inpaint_ADF_images',
            'inpaint_CBED_diff_history',
            'label_map_history',
        ]
        

        for lbl, arr_list, cfg in zip(self.image_labels, lists, self.image_configs):
            if hasattr(self.data_model, arr_list):
                arr_list = getattr(self.data_model, arr_list)
            else:
                ax = lbl.gca()
                ax.clear()
                lbl.canvas.draw_idle()  # Trigger a repaint of the canvas
                continue
            if arr_list:
                # Some historical experiments recorded only a subset of the
                # display histories.  Keep showing the latest available frame
                # for each panel instead of blanking it when another history
                # has advanced further.
                arr = arr_list[min(idx, len(arr_list) - 1)]
                if arr is not None and arr.size != 0:
                    # Apply colormap (returns a QImage)
                    ax = lbl.gca()
                    ax.clear()
                    ax.imshow(arr, cmap=cfg["colormap"])
                    ax.set_title(cfg["title"])
                    ax.axis('off')
                    ax.set_aspect('equal')
                    
                else:
                    ax = lbl.gca()
                    ax.clear()
            else:
                ax = lbl.gca()
                ax.clear()
                ax.set_title(cfg["title"])
                ax.text(
                    0.5,
                    0.5,
                    "Not recorded\nin this experiment",
                    ha="center",
                    va="center",
                    transform=ax.transAxes,
                )
                ax.axis('off')
            lbl.canvas.draw_idle()  # Trigger a repaint of the canvas

    def update_images(self):
        """
        Call this method from your calculation engine when a new frame has been appended
        to each of the eight image‐lists in data_model. This will:
            1. Update the slider's maximum.
            2. Move the slider to the latest index.
            3. Trigger a repaint of the latest frame.
        """
        self.data_model = self.parent.data_model
        length = len(self.data_model.CBED_diff_history)  # Assuming all lists are of equal length
        print(f"Updating images, current length: {length}")
        if length <= 0:
            return

        new_max = length - 1
        self.slider.setMaximum(new_max)
        self.slider.setValue(new_max)
        self._display_index(new_max)
        # The valueChanged signal will call _display_index(new_max)
    
class CBED_viewer(QWidget):
    class MapWithCursor(SaveableFigureCanvas):
        cursor_released_signal = pyqtSignal(int, int)  # Signal to emit when cursor is released
        def __init__(self, parent):
            
            self.fig = Figure(figsize=(10,10))
            super().__init__(self.fig)
            self.parent = parent
            self.ax = self.fig.add_subplot(111)

            self.plot_cbed_clusters = False
            
            self.curr_x = 0
            self.curr_y = 0

            self.im = None

            self.redraw()  # Initial draw of the map


            self._press = False
            self.mpl_connect('button_press_event', self.on_press)
            self.mpl_connect('button_release_event', self.on_release)
            self.mpl_connect('motion_notify_event', self.on_motion)

        def redraw(self):
            self.data_model = self.parent.data_model
            if self.parent.data_model.take_HAADF:
                if len(self.parent.data_model.HAADF_history) > 0:
                    # Resize the last HAADF map to the current FOV
                    self.adf_map = cv2.resize(self.parent.data_model.HAADF_history[-1], self.parent.data_model.FOV, interpolation=cv2.INTER_AREA)
                else:
                    # If no HAADF history, create an empty map
                    self.adf_map = np.zeros(self.parent.data_model.FOV)
            else:
                
                if hasattr(self.parent.data_model, 'ADF_images') and len(self.parent.data_model.ADF_images) > 0:
                    self.adf_map = self.parent.data_model.ADF_images[-1]
                else:
                    self.adf_map = np.zeros(self.parent.data_model.FOV)

            if len(self.parent.data_model.acquired_positions_history) > 0:
                self.acquired_positions_map = self.parent.data_model.acquired_positions_history[-1]
            else:
                self.acquired_positions_map = np.zeros(self.parent.data_model.FOV)


            #if self.im is None:
            #    self.im = self.ax.imshow(self.adf_map, cmap='gray')
            #else:
            #    self.ax.clear()
            #    self.im.set_data(self.adf_map)
            #    print('adf map shape', self.adf_map.shape)
            self.ax.clear()
            
            self.im = self.ax.imshow(self.adf_map, cmap='gray')
            if not self.plot_cbed_clusters:
                self.ax.imshow(self.acquired_positions_map, cmap='Oranges', alpha=0.25)
            elif not hasattr(self.parent.data_model, 'clustering_labels'):
                self.ax.imshow(self.acquired_positions_map, cmap='Oranges', alpha=0.25)
            else:
                self.ax.imshow(self.parent.data_model.clustering_labels, cmap="Set3", alpha=0.75)


            self.vline = self.ax.axvline(x=self.curr_x, color='red', linestyle='--')
            self.hline = self.ax.axhline(y=self.curr_y, color='red', linestyle='--')
            self.draw_idle()

        def plot_cbed_clusters_checkbox_changed(self, state):
            self.plot_cbed_clusters = state
            self.redraw()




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
                    self.cursor_released_signal.emit(x, y)  # Emit the signal with cursor coordinates
        
    
    def __init__(self, parent):
        super().__init__()
        self.parent = parent
        self.data_model = self.parent.data_model
        self.canvas = self.MapWithCursor(self.parent)
        self.canvas.cursor_released_signal.connect(lambda x, y: self._update(x,y))
        self.canvas.ax.set_title('HAADF map')

        self.plot_cbed_clusters_checkbox = QCheckBox('Plot CBED clusters')
        self.plot_cbed_clusters_checkbox.setChecked(False)
        self.plot_cbed_clusters_checkbox.stateChanged.connect(lambda state: self.canvas.plot_cbed_clusters_checkbox_changed(state))

        
        overall_layout = QHBoxLayout()
        left_panel = QVBoxLayout()
        overall_layout.addLayout(left_panel)
        left_panel.setContentsMargins(10, 10, 10, 10)
        left_panel.addWidget(self.plot_cbed_clusters_checkbox)
        left_panel.addWidget(self.canvas)
        self.setLayout(overall_layout)

        right_panel = QVBoxLayout()
        overall_layout.addLayout(right_panel)
        right_panel.setContentsMargins(10, 10, 10, 10)

        self.train_backend_button = QPushButton("(Re)Train Inpainting Backend")
        self.train_backend_button.clicked.connect(self.parent.train_backend_wrapper)
        right_panel.addWidget(self.train_backend_button)

        self.cluster_button = QPushButton("Cluster CBEDs")
        self.cluster_button.clicked.connect(self.parent.cluster_cbeds)
        right_panel.addWidget(self.cluster_button)

        self.backend_widget = CustomComboBox(
            items=['NMF', 'autoencoder'],
            default=self.parent.backend_model_name)
        self.backend_widget.currentTextChanged.connect(lambda: self.parent.set_backend(self.backend_widget.currentText()))

        self.latent_dim_widget = QSpinBox()
        self.latent_dim_widget.setRange(4,17)
        self.latent_dim_widget.setValue(self.parent.latent_dim)
        self.latent_dim_widget.setSingleStep(1)
        self.latent_dim_widget.valueChanged.connect(lambda: self.parent.set_latent_dim(self.latent_dim_widget.value()))

        self.n_clusters_widget = QSpinBox()
        self.n_clusters_widget.setRange(3, 10)
        self.n_clusters_widget.setValue(self.parent.n_clusters)
        self.n_clusters_widget.setSingleStep(1)
        self.n_clusters_widget.valueChanged.connect(lambda: setattr(self.parent, 'n_clusters', self.n_clusters_widget.value()))
        
        backend_layout = QHBoxLayout()
        backend_layout.addWidget(QLabel('Backend:'))
        backend_layout.addWidget(self.backend_widget)
        backend_layout.addWidget(QLabel('Latent Dim:'))
        backend_layout.addWidget(self.latent_dim_widget)
        backend_layout.addWidget(QLabel('N Clusters:'))
        backend_layout.addWidget(self.n_clusters_widget)
        right_panel.addLayout(backend_layout)

        self.cbed_norm_range_selector = RangeSelector(parent = self.parent)
        self.cbed_norm_range_selector.lower_spin.setValue(self.data_model.cbed_norm_lower)
        self.cbed_norm_range_selector.upper_spin.setValue(self.data_model.cbed_norm_upper)
        self.cbed_norm_range_selector.lower_spin.valueChanged.connect(lambda: setattr(self.data_model, 'cbed_norm_lower', self.cbed_norm_range_selector.lower_spin.value()))
        self.cbed_norm_range_selector.upper_spin.valueChanged.connect(lambda: setattr(self.data_model, 'cbed_norm_upper', self.cbed_norm_range_selector.upper_spin.value()))
        self.cbed_norm_range_selector.lower_spin.valueChanged.connect(lambda: self._update(self.canvas.curr_x, self.canvas.curr_y))
        self.cbed_norm_range_selector.upper_spin.valueChanged.connect(lambda: self._update(self.canvas.curr_x, self.canvas.curr_y))

        right_panel.addWidget(self.cbed_norm_range_selector)



        
        self.cbed_figure = Figure(figsize=(5,10))
        self.cbed_canvas = SaveableFigureCanvas(self.cbed_figure)
        right_panel.addWidget(self.cbed_canvas)

        self.cbed_ax1 = self.cbed_figure.add_subplot(211)
        self.cbed_ax2 = self.cbed_figure.add_subplot(212)

        

    def _update(self, x, y):
        self.data_model = self.parent.data_model
        self.cbed_ax1.clear()
        position = (y, x)
        cbed_record = self.data_model.convenient_dataset.get(position)
        if cbed_record is None:
            cbed_record = self.data_model.exp_dataset.get(position)

        if cbed_record is None:
            self.cbed_ax1.text(
                0.5,
                0.5,
                "No CBED recorded\nat this position",
                ha="center",
                va="center",
                transform=self.cbed_ax1.transAxes,
            )
        elif self.data_model.spectral_type == 'cbed':
            self.cbed_ax1.imshow(
                contrast_stretch(
                    cbed_record['data'],
                    self.data_model.cbed_norm_lower,
                    self.data_model.cbed_norm_upper,
                ),
                cmap='gray',
                alpha=0.8,
            )
        elif self.data_model.spectral_type == 'eels':
            self.cbed_ax1.plot(
                self.data_model.eels_energy_axis,
                np.sum(np.log10(cbed_record['data'] + 1), axis=0),
                color='black',
            )
        self.cbed_ax1.set_title(f'{y},{x}')

        self.cbed_ax2.clear()
        if self.data_model.current_backend is not None:
            impainted_cbed = getattr(self.data_model, 'impainted_cbeds', {}).get(position)
            if self.data_model.spectral_type == 'cbed':
                if impainted_cbed is not None:
                    self.cbed_ax2.imshow(impainted_cbed)
            elif self.data_model.spectral_type == 'eels' and impainted_cbed is not None:
                self.cbed_ax2.plot(
                    self.data_model.eels_energy_axis,
                    np.sum(impainted_cbed, axis=0),
                    color='black',
                )


        self.cbed_canvas.draw_idle()
        
        


                    # Here you can add any additional logic you want to execute on release

    


# if __name__ == "__main__":
#     # Example usage
#     import numpy as np
#     from PyQt6.QtCore import QTimer

#     class DummyDataModel:
#         """
#         Example stand‐in for your real data model. In practice, replace this class
#         with your own, ensuring it has the eight lists of 2D NumPy arrays.
#         """
#         def __init__(self):
#             base = np.zeros((128, 128), dtype=np.uint8)
#             self.BF_images = [base.copy()]
#             self.ADF_images = [base.copy()]
#             self.CBED_diff_history = [base.copy()]
#             self.acquired_positions_history = [base.copy()]
#             self.inpaint_BF_images = [base.copy()]
#             self.inpaint_ADF_images = [base.copy()]
#             self.inpaint_CBED_diff_history = [base.copy()]
#             self.label_map_history = [base.copy()]

#         def append_dummy_frame(self):
#             """Simulate new frames by adding random noise images."""
#             self.BF_images.append(np.random.randint(0, 256, (128, 128), dtype=np.uint8))
#             self.ADF_images.append(np.random.randint(0, 256, (128, 128), dtype=np.uint8))
#             self.CBED_diff_history.append(np.random.randint(0, 256, (128, 128), dtype=np.uint8))
#             self.acquired_positions_history.append(np.random.randint(0, 256, (128, 128), dtype=np.uint8))
#             self.inpaint_BF_images.append(np.random.randint(0, 256, (128, 128), dtype=np.uint8))
#             self.inpaint_ADF_images.append(np.random.randint(0, 256, (128, 128), dtype=np.uint8))
#             self.inpaint_CBED_diff_history.append(np.random.randint(0, 256, (128, 128), dtype=np.uint8))
#             self.label_map_history.append(np.random.randint(0, 256, (128, 128), dtype=np.uint8))

#     app = QApplication(sys.argv)

#     # Instantiate your real data model here; using DummyDataModel for demonstration
#     model = DummyDataModel()

#     # Example custom configurations (override titles or colormaps as desired)
#     custom_configs = [
#         {"title": "Bright Field",        "colormap": "gray"},
#         {"title": "Dark Field",          "colormap": "gray"},
#         {"title": "Variation Map",       "colormap": "magma"},
#         {"title": "Acquired Positions",  "colormap": "cividis"},
#         {"title": "Inpainted Bright",    "colormap": "gray"},
#         {"title": "Inpainted Dark",      "colormap": "gray"},
#         {"title": "Inpainted Variation", "colormap": "magma"},
#         {"title": "Attention Cluster",   "colormap": "nipy_spectral"},
#     ]

#     tracker = LiveDataTracker(
#         data_model=model,
#         image_size_inches=2.0,
#         image_configs=custom_configs
#     )
#     tracker.show()

#     # Simulate appending new frames every 3 seconds
#     def add_frame():
#         model.append_dummy_frame()
#         tracker.update_images()

#     timer = QTimer()
#     timer.timeout.connect(add_frame)
#     timer.start(3000)  # every 3000 ms = 3 seconds

#     sys.exit(app.exec())
