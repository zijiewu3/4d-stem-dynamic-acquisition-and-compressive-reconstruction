
import time
import numpy as np
#import matplotlib.pyplot as plt
import win32com.client  
import os
import sys
#import atomai as aoi

#from nion.utils import Registry
import json
import torch
import time 
import win32com.client, pythoncom
import os
#from pyscanner_cbed_acquisition import FPGA_control, ronchi_acquisition

#from nion.swift.Facade import API_1 as api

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



dim = 128
FPGAscan        = labview_og.getvireference(VI_path)

x = np.zeros(20000)
x[10000:] = 3.3

x10 = np.array(list(x)*3)
print(x10)



import json
# Imports "JSON" library
import requests
import copy
# Imports "requests" library
dict_data = {'value':8040.0}
# Prepare the dictionary (a "value" with the value 8040.0)
data_json = json.dumps(dict_data)
# Convert the dictionary to JSON
r = requests.get('http://10.42.41.10/detector/api/1.8.0/config/trigger_mode', data=data_json)
print(r.json())
r = requests.put('http://10.42.41.10/detector/api/1.8.0/config/trigger_mode', json={'value':'exts'})
r = requests.get('http://10.42.41.10/detector/api/1.8.0/config/trigger_mode', data=data_json)
print(r.json())

r = requests.put('http://10.42.41.10/detector/api/1.8.0/config/nimages', json={'value': 1})
r = requests.put('http://10.42.41.10/detector/api/1.8.0/config/ntrigger', json={'value': 3})

r = requests.put('http://10.42.41.10/detector/api/1.8.0/config/frame_time', json={'value': 0.05})
r = requests.put('http://10.42.41.10/detector/api/1.8.0/config/count_time', json={'value':0.05})

headers = {
    "Content-Type": "application/json"
}

response = requests.put('http://10.42.41.10/filewriter/api/1.8.0/config/mode', json={'value':'enabled'}, headers=headers)
print('fw response', response)

arm = requests.put('http://10.42.41.10/detector/api/1.8.0/command/arm', json={})
print(arm)



#send vectors to PyScanner
FPGAscan = labview_og.getvireference(VI_path)
FPGAscan.setcontrolvalue('scan_type',0) #set scan type to user-defined scan


FPGAscan.setcontrolvalue('UI_AO2_V',x10.tolist())
FPGAscan.setcontrolvalue('do_set_output_val')
FPGAscan.setcontrolvalue('do_scan_update', 1)
updating = True
while (updating==True):
    updating = FPGAscan.getcontrolvalue('do_scan_update')
    
#do scan and wait until scan is complete    
FPGAscan.setcontrolvalue('do_scan', 1)
scanning = True
while (scanning==True):
    scanning = FPGAscan.getcontrolvalue('do_scan')

time.sleep(2)
# arm = requests.put('http://10.42.41.10/detector/api/1.8.0/command/disarm', json={})
print(arm)

