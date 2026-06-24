
import time
import numpy as np
#import matplotlib.pyplot as plt
import win32com.client  
import os
import sys
#import atomai as aoi

from nion.utils import Registry
import json
#import torch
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

#interactive 	= api_broker.get_interactive(version='~1.0')
#api 			= api_broker.get_api(version='~1.0')
#stem_controller = Registry.get_component("stem_controller")
#scan 			= stem_controller.scan_controller
##camera          = api.get_hardware_source_by_id("orca_camera", "1") # is this dectris? need to double check
#window 	        = api.application.document_windows[0]




try:
    labview_og = win32com.client.Dispatch(app_name)
except Exception as e:
    # exe_path = 'E:\\FPGA 04192023\\STEM FPGA\\builds\\BEPyAE.exe' # this is not called pyscanner, but still *opens* pyscanner (in addition to the BEPs ui) # og C:\\Users\\sjz\\Dropbox (ORNL)\\0 FPGA PyScanner\\FPGA PyScanner 120222 01\\builds\\PyScanner_01.exe'
    os.startfile(exe_path)
    time.sleep(5) # Why?
    labview_og = win32com.client.Dispatch(app_name)
# labview_og      = win32com.client.Dispatch(app_name)


dim = 128
FPGAscan        = labview_og.getvireference(VI_path)
#scan_window = live_library_items(api, '4DSTEM_dynamic', window, dim)
#fpga = FPGA_control(FPGAscan, interactive, api, stem_controller)

#RONCHI = api.get_hardware_source_by_id("dectris_ela", "1")
#ronchi = ronchi_acquisition(RONCHI, interactive, api, stem_controller)

##print('exit')
import sys
##sys.exit(10)

# usually will want this.
print("making current position start position (FPGA)")
FPGAscan.setcontrolvalue("make_cur_pos_start_pos", 1)

x = np.linspace(-2.5, 2.5, 32)
y = np.linspace(-2.5, 2.5, 32)

# Generate the 2D grid
x_grid, y_grid = np.meshgrid(x, y)

x_vec = np.repeat(x_grid.flatten(), 5000)
y_vec = np.repeat(y_grid.flatten(), 5000)
from test import test_filewriter

FPGAscan.setcontrolvalue('UI_AO0_V',x_vec.tolist())
FPGAscan.setcontrolvalue('UI_AO1_V',y_vec.tolist())
VI = FPGAscan
VI.setcontrolvalue('do_scan_update', 1)
updating = True
while (updating==True):
    updating = VI.getcontrolvalue('do_scan_update')

test_filewriter()
VI.setcontrolvalue('do_scan', 1)
scanning = True
while (scanning==True):
    scanning = VI.getcontrolvalue('do_scan')


print("Done")
image_AI0 = np.matrix.transpose(np.asarray(VI.getcontrolvalue('image_AI0')))
np.savetxt('adf_fpga.png', image_AI0)