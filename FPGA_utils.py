
import time
import numpy as np
#import matplotlib.pyplot as plt
import win32com.client  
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




def set_VO(dim, pixel_time, FPGA_framerate):
    pixel_ts = int(pixel_time/FPGA_framerate)
    trigger_length = int(pixel_ts*0.1)
    dead_time = int(pixel_ts*0.1)
    
    beam_pos = []
    AO2s = []
    for i in np.linspace(-2.5, 2.5, dim):
        for j in np.linspace(-2.5, 2.5, dim):
            beam_pos += [[i,j]]*pixel_ts
            
            AO2s += [0]*dead_time
            AO2s += [3.3]*trigger_length
            AO2s += [0]*(pixel_ts-trigger_length-dead_time)
    beam_pos = np.array(beam_pos)
    AO0s = beam_pos[:,0]
    AO1s = beam_pos[:,1]
    return AO0s, AO1s, AO2s

def set_VO_custom(points, pixel_time, FPGA_framerate, HAADF_only = "False"):

    pixel_ts = int(pixel_time/FPGA_framerate) # number of FPGA  timesteps at each pixel
    trigger_length = int(pixel_ts*0.1) # duration of the pulse
    dead_time = int(pixel_ts*0.1) # duration of the "dead time" before the pulse
    print(f"pixel_ts: {pixel_ts}, trigger_length: {trigger_length}, dead_time: {dead_time}")
    beam_pos = []
    AO2s = []

    
    for point in points:
        if point[0] < -2.5 or point[0] > 2.5 or point[1] < -2.5 or point[1] > 2.5:
            KeyError('invalid voltage')

        beam_pos += [[point[0],point[1]]]*pixel_ts
        if HAADF_only:
            AO2s += [0]*pixel_ts
        else:
            AO2s += [0]*dead_time

            AO2s += [3.3]*trigger_length

            AO2s += [0]*(pixel_ts-trigger_length-dead_time)
        

    
    beam_pos = np.array(beam_pos)
    AO0s = beam_pos[:,0]
    AO1s = beam_pos[:,1]

    return AO0s, AO1s, AO2s

def arm_FPGA(FPGAscan, AO0s, AO1s, AO2s):
    FPGAscan.setcontrolvalue('scan_type',0) #set scan type to user-defined scan
    
    FPGAscan.setcontrolvalue('UI_AO0_V',AO0s.tolist())   
    FPGAscan.setcontrolvalue('UI_AO1_V',AO1s.tolist())   
    FPGAscan.setcontrolvalue('UI_AO2_V',list(AO2s))   
    #FPGAscan.setcontrolvalue('do_set_output_val')
    FPGAscan.setcontrolvalue('do_scan_update', 1)

    updating = True
    while (updating==True):
        updating = FPGAscan.getcontrolvalue('do_scan_update')


