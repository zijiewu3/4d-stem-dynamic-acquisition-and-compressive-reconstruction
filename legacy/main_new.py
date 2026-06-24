from wrappers import *
from FPGA_utils import *
from FPGA_utils import FPGAscan
import matplotlib.pyplot as plt
import os
import sys
#import atomai as aoi

#from nion.utils import Registry
import json
#import torch
import time 
import win32com.client, pythoncom
import os
#from pyscanner_cbed_acquisition import FPGA_control, ronchi_acquisition

#from nion.swift.Facade import API_1 as api

### FPGA initialization block
app_name        = "PyScanner01.Application"
VI_path         = "C:\\FPGA\\FPGA_PyScanner 092023 01\\FPGA_PyScanner 092023 01\\FPGA_PyScanner.exe\\FPGA PyScanner\\FPGA_PyScanner_01.vi"   # was: 06052023
exe_path        = "C:\\FPGA\\FPGA_PyScanner 092023 01\\FPGA_PyScanner 092023 01\\FPGA_PyScanner.exe"  		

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

###
http = HTTPParameterClient(timeout=10)
response = http.get_param('detector','ntrigger')
print(response)
response = http.set_param('detector', 'ntrigger', 19)
#print(response)
#r = requests.put('http://10.42.41.10/detector/api/1.8.0/config/nimages', json={'value': 1})

response = http.get_param('detector','ntrigger')
print(response)

AO0s, AO1s, AO2s = set_VO(dim=16, pixel_time = 1e-4, FPGA_framerate=1e-5)
fig = plt.figure()
plt.plot(AO0s, label='AO0')
plt.plot(AO1s, label='AO1')
plt.plot(AO2s, label='AO2')