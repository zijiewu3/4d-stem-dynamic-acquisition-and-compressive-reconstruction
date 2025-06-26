
import time
import numpy as np
import matplotlib.pyplot as plt
import win32com.client  
import os
import sys
import atomai as aoi

from nion.utils import Registry
import json
import torch
import time 
import win32com.client, pythoncom
import os
from pyscanner_cbed_acquisition import FPGA_control, ronchi_acquisition


def live_library_items(api, scan, window, dim):

    displays = window.all_display_panels
    display_channels = []
    for display in displays:
        try:
            display_channels.append(display.data_item.title)
        except AttributeError:
            pass
    
    if scan not in display_channels:
        index = None
        api.library.create_data_item_from_data(np.zeros((dim,dim)), scan)

        raise AttributeError("Please place AFC Live and ADF Live windows into active library space.")
    else:
        index = display_channels.index(scan)
        index = display_channels.index(scan)

    ###############################################################
    scan_window = displays[index]
    ###############################################################

    

    return scan_window



app_name        = "PyScanner01.Application"
VI_path         = "C:\\FPGA\\FPGA_PyScanner 092023 01\\FPGA_PyScanner 092023 01\\FPGA_PyScanner.exe\\FPGA PyScanner\\FPGA_PyScanner_01.vi"   # was: 06052023
exe_path        = "C:\\FPGA\\FPGA_PyScanner 092023 01\\FPGA_PyScanner 092023 01\\FPGA_PyScanner.exe"  		

#set up and connect fpga
torch.cuda.empty_cache()

interactive 	= api_broker.get_interactive(version='~1.0')
api 			= api_broker.get_api(version='~1.0')
stem_controller = Registry.get_component("stem_controller")
scan 			= stem_controller.scan_controller
camera          = api.get_hardware_source_by_id("orca_camera", "1") # is this dectris? need to double check
window 	        = api.application.document_windows[0]




try:
    labview_og = win32com.client.Dispatch(app_name)
except Exception as e:
    # exe_path = 'E:\\FPGA 04192023\\STEM FPGA\\builds\\BEPyAE.exe' # this is not called pyscanner, but still *opens* pyscanner (in addition to the BEPs ui) # og C:\\Users\\sjz\\Dropbox (ORNL)\\0 FPGA PyScanner\\FPGA PyScanner 120222 01\\builds\\PyScanner_01.exe'
    os.startfile(exe_path)
    time.sleep(5) # Why?
    labview_og = win32com.client.Dispatch(app_name)
# labview_og      = win32com.client.Dispatch(app_name)


dim = 256
FPGAscan        = labview_og.getvireference(VI_path)
scan_window = live_library_items(api, '4DSTEM_dynamic', window, dim)
fpga = FPGA_control(FPGAscan, interactive, api, stem_controller)

RONCHI = api.get_hardware_source_by_id("dectris_ela", "1")
ronchi = ronchi_acquisition(RONCHI, interactive, api, stem_controller)
max_angle = 23.33
##print('exit')
import sys
##sys.exit(10)

# usually will want this.
print("making current position start position (FPGA)")
FPGAscan.setcontrolvalue("make_cur_pos_start_pos", 1)

x = np.linspace(-2.5, 2.5, 8)
y = np.linspace(-2.5, 2.5, 8)

# Generate the 2D grid
x_grid, y_grid = np.meshgrid(x, y)

x_grid = x_grid.flatten()
y_grid = y_grid.flatten()
print(x_grid.shape)
# Combine x and y into a single 2D array
visiting_pixels = np.zeros((len(x_grid), 2))
visiting_pixels[:,0] = x_grid
visiting_pixels[:,1] = y_grid



stack = np.zeros((4*4, dim, dim))
haadf = np.zeros(dim*dim)

#get camera ready
frame_parameters = RONCHI.get_frame_parameters()
frame_parameters['exposure_ms'] = 5 #ms
#1 ms*100 points = 0.1 second
AO0s = []
AO1s = []
for x in x_grid:
    AO0s += [x]*10000
for y in y_grid:
    AO1s += [y]*10000





stack = ronchi.acquire_frame_series(8*8*2)
fpga.visit_position_series(AO0s, AO1s)

stack = np.array(stack)

descriptor = api.create_data_descriptor(is_sequence=True, collection_dimension_count = 0, datum_dimension_count = 2)
		
full_data = api.create_data_and_metadata(stack, data_descriptor = descriptor)

full_data.dimensional_calibrations[1].offset = 0
full_data.dimensional_calibrations[1].scale = max_angle*2/dim
full_data.dimensional_calibrations[1].units = 'eV'
full_data.dimensional_calibrations[2].offset = 0
full_data.dimensional_calibrations[2].scale = max_angle*2/dim
full_data.dimensional_calibrations[2].units = 'eV'

library_cbed_item = api.library.create_data_item_from_data_and_metadata(full_data, title=f'Exp 000 stack')
library_adf_item = api.library.create_data_item_from_data(haadf.reshape((dim, dim)), title=f'HAADF 000 stack')



#set up a data series for the 4d stem data
