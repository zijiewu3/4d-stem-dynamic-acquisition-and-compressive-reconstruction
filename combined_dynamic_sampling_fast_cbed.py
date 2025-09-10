#can we do  both?
from live_data_tracker import sparse_sampling_gui
from sparse_acquisition_dev_script_060225 import dynamic_acquisition
from rapid_cbed import rapid_cbed
from rapid_cbed_gui import rapid_cbed_gui
from PyQt6.QtWidgets import QApplication, QWidget
import sys
from PyQt6 import QtCore, QtWidgets
import pickle
class combined_dynamic_sampling_fast_cbed(QWidget):
    def __init__(self, sparse = None):
        super().__init__()
        if sparse is None:
            self.sparse = dynamic_acquisition()
        else:
            self.sparse = sparse
        self.sparse_gui = sparse_sampling_gui(self.sparse)
        self.RapidCbed = rapid_cbed()
        self.RapidCbedGUI = rapid_cbed_gui(self.RapidCbed)
        self.fast_cbed_tab = self.RapidCbedGUI
        self.sparse_gui.tabs.addTab(self.fast_cbed_tab, "Fast CBED")
        self.sync_haadf_button = QtWidgets.QPushButton("Sync HAADF from dynamic sampling")
        self.RapidCbedGUI.left_layout.addWidget(self.sync_haadf_button)
        self.sync_haadf_button.clicked.connect(self.sync_sparse_cbed)

        

    def sync_sparse_cbed(self):
        print('syncing sparse cbed from dynamic sampling to fast cbed...')
        #to_be_synced = self.sparse_gui.cbed_tab.canvas.fig
        # pickle the figure and send it to the fast cbed tab
        #buf = pickle.dumps(to_be_synced)
        #self.fast_cbed_tab.haadf_canvas.fig = pickle.loads(buf)
        #self.fast_cbed_tab.haadf_canvas.ax = self.fast_cbed_tab.haadf_canvas.fig.gca()
        # pass over the curr_x and curr_y
        self.RapidCbed.cbed_position[0] = self.sparse_gui.cbed_tab.canvas.curr_x
        self.RapidCbed.cbed_position[1] = self.sparse_gui.cbed_tab.canvas.curr_y

        #self.fast_cbed_tab.haadf_canvas.curr_x = self.sparse_gui.cbed_tab.canvas.curr_x
        #self.fast_cbed_tab.haadf_canvas.curr_y = self.sparse_gui.cbed_tab.canvas.curr_y

        self.fast_cbed_tab.haadf_canvas.adf_map = self.sparse_gui.cbed_tab.canvas.adf_map
        self.RapidCbed.haadf = self.sparse_gui.cbed_tab.canvas.adf_map
        self.fast_cbed_tab.haadf_canvas.redraw_without_sync_from_data_model()
        self.fast_cbed_tab._update_cbed_position()
        print('current x,y:', self.fast_cbed_tab.haadf_canvas.curr_x, self.fast_cbed_tab.haadf_canvas.curr_y)

    


        


if __name__ == "__main__":
    app = QApplication(sys.argv)
    sparse = dynamic_acquisition()
    sparse.haadf_exposure_time = 1e-5
    sparse.cbed_exposure_time = 5e-4
    sparse.haadf_FOV = [512, 512]
    sparse.make_convenient_dataset = True
    sparse.crop_detector = [158, 482, 538, 862]  #for 512
    sparse.rescale_detector = [256, 256]
    sparse.initial_step = 8
    sparse.take_HAADF = True
    sparse.BF_range = [0,10]
    sparse.experiment_type = 'experiments'
    sparse.ADF_range = [20, 2000]
    _all = combined_dynamic_sampling_fast_cbed(sparse=sparse)
    
    
    _all.sparse_gui.show()
    sys.exit(app.exec())