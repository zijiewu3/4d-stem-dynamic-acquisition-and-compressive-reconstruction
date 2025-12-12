#can we do  both?
import traceback
import cv2
import copy
import numpy as np
from gui_util import contrast_stretch
from live_data_tracker import sparse_sampling_gui
from sparse_acquisition_dev_script_060225 import dynamic_acquisition
from rapid_cbed import rapid_cbed
from rapid_cbed_gui import rapid_cbed_gui
from PyQt6.QtWidgets import QApplication, QWidget
import sys
from PyQt6 import QtCore, QtWidgets
import matplotlib.pyplot as plt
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
        self.do_cbed_nmf_button = QtWidgets.QPushButton("Do CBED NMF")
        self.RapidCbedGUI.right_layout.addWidget(self.do_cbed_nmf_button)
        self.do_cbed_nmf_button.clicked.connect(self.do_cbed_nmf)
        self.sync_from_ds = QtWidgets.QCheckBox("Sync NMF model from dynamic sampling")
        self.RapidCbedGUI.right_layout.addWidget(self.sync_from_ds)

        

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

    def do_cbed_nmf(self):
        try:
            self.RapidCbedGUI.rescale_detector = self.sparse.rescale_detector
            self.RapidCbedGUI.crop_detector = self.sparse.crop_detector

            
            
            imgs = copy.deepcopy(self.RapidCbed.images)
            crop = self.RapidCbedGUI.crop_detector
            imgs = imgs[:, crop[0]:crop[1],crop[2]:crop[3]]
            print(imgs.shape)
            imgs = contrast_stretch(imgs, self.sparse.cbed_norm_lower, self.sparse.cbed_norm_upper)
            imgs = (imgs-imgs.min())/(imgs.max()-imgs.min())
            all_acquired_cbeds_transformed = np.array([cv2.resize(img, self.RapidCbedGUI.rescale_detector, interpolation=cv2.INTER_AREA) for img in imgs])

            #all_acquired_cbeds_transformed = contrast_stretch(imgs, self.sparse.cbed_norm_lower, self.sparse.cbed_norm_upper)        
            if self.sync_from_ds.isChecked():
                self.RapidCbedGUI.cbed_nmf_model = self.sparse_gui.current_backend
                embedded = self.RapidCbedGUI.cbed_nmf_model.transform(all_acquired_cbeds_transformed.reshape(all_acquired_cbeds_transformed.shape[0], -1))
            else:
                from sklearn.decomposition import NMF
                self.RapidCbedGUI.cbed_nmf_model = NMF(n_components=self.sparse_gui.latent_dim, init='nndsvda', random_state=42, max_iter=200, verbose=1)
                embedded = self.RapidCbedGUI.cbed_nmf_model.fit_transform(all_acquired_cbeds_transformed.reshape(all_acquired_cbeds_transformed.shape[0], -1))

            self.RapidCbedGUI.cbed_nmf_canvas.ax.clear()
            colors = plt.cm.tab10.colors
            for i in range(self.RapidCbedGUI.cbed_nmf_model.n_components):
                self.RapidCbedGUI.cbed_nmf_canvas.ax.plot(embedded[:,i], label=f'Comp. {i+1}', color=colors[i%10])
            self.RapidCbedGUI.cbed_nmf_canvas.ax.legend()
            self.RapidCbedGUI.cbed_nmf_canvas.draw_idle()

            self.RapidCbedGUI.nmf_figure.clear()
            for i in range(self.RapidCbedGUI.cbed_nmf_model.n_components):
                component = self.RapidCbedGUI.cbed_nmf_model.components_[i].reshape(self.RapidCbedGUI.rescale_detector)
                temp_ax = self.RapidCbedGUI.nmf_figure.add_subplot(2, self.RapidCbedGUI.cbed_nmf_model.n_components//2+1, i+1)
                temp_ax.imshow(component, cmap='gray')
                temp_ax.set_title(f'Comp. {i+1}', color = colors[i%10])
                temp_ax.axis('off')
            self.RapidCbedGUI.nmf_components_canvas.draw_idle()

        except Exception as e:
            # print the full traceback
#            print("Error during CBED NMF:", e)        
            traceback.print_exc()
            print("Error during CBED NMF:", e)        



        



    


        


if __name__ == "__main__":
    app = QApplication(sys.argv)
    sparse = dynamic_acquisition()
    sparse.haadf_exposure_time = 1e-5
    sparse.cbed_exposure_time = 5e-4
    sparse.haadf_FOV = [512, 512]
    sparse.make_convenient_dataset = True
    sparse.crop_detector = [100, 424, 538, 862]  #for 512
    sparse.rescale_detector = [128, 128]
    sparse.initial_step = 8
    sparse.take_HAADF = True
    sparse.BF_range = [0,10]
    sparse.experiment_type = 'experiments'
    sparse.ADF_range = [20, 2000]
    _all = combined_dynamic_sampling_fast_cbed(sparse=sparse)
    
    
    _all.sparse_gui.show()
    sys.exit(app.exec())