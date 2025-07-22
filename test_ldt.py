from live_data_tracker import sparse_sampling_gui
from sparse_acquisition_dev_script_060225 import dynamic_acquisition, load_from_file
import numpy as np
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


from PyQt6.QtWidgets import QApplication
import sys
import time
app = QApplication(sys.argv)

    # Instantiate your real data model here; using DummyDataModel for demonstration
sparse = dynamic_acquisition() # Don't change this name. You don't save data with this name.
sparse.experiment_type = 'experiments' # 'experiments' to acquire data. 'synth' to load generic 4d-stem datasets.
if sparse.experiment_type == 'synth':
    import pickle
    st = time.time()
    filepath = "C:/Users/zwx/Documents/"
    fname = filepath + "test_sparse_220250510_WO3_streamingexample_full_reduced.pkl" # .npy
    with open(fname, 'rb') as f:
        sparse.full_dataset = pickle.load(f)
    sparse.experiment_type = "synth"        
    sparse.exp_dataset = {}
    for ki, key in enumerate(list(np.ndindex((128, 128)))):
        sparse.exp_dataset[key] = {'data':sparse.full_dataset[ki], 'x':key[0], 'y':key[1]}

    
        
    print('load time:', time.time() - st, 'seconds')
# HAADF acquisition variables
sparse.take_HAADF = False
sparse.haadf_exposure_time = 1e-5 # seconds
sparse.haadf_FOV = [128,128]

# CBED acquisition variables
sparse.FOV = [128,128] # overwritten during synthetic experiments
sparse.make_convenient_dataset = True
sparse.make_convenient_fft = False
sparse.crop_detector = [126, 146, 0, 1028] # top,bottom,left,right
sparse.rescale_detector = [128,128] # pixels
sparse.cbed_exposure_time = 1e-3 # seconds

# adjust VDF 4D-STEM range
sparse.BF_range = [-0.5, 0.5] # In pixels
sparse.ADF_range = [2,8] # In pixels
sparse.VDF_source = 'exp' # 'exp' or 'conv'

sparse.streaming = False
sparse.filewriter = True

# adjust dynamic sampling variables
sparse.initial_step = 4 # must be power of 2
sparse.quant_method = 'eels_gaussian_fit'
sparse.quant_source = 'conv'
sparse.adjust_clustering_results = 1
sparse.clustering_method = 'k_means'
sparse.plot = False

sparse.spectral_type = 'eels'
sparse.eels_dispersion = 0.07946
sparse.eels_offset = -50 * sparse.eels_dispersion

# Take nonsparse dataset (proof of concept verification)
sparse.take_nonsparse = False # Note, currently assumes same FOV as sparse dataset and square
sparse.begin_experiment()
gui = sparse_sampling_gui(sparse)
gui.show()
sys.exit(app.exec())

