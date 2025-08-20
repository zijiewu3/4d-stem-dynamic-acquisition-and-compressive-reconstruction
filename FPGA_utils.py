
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
VI_path         = "C:\\FPGA\\PyScanner_FPGA_6124_01\\PyScanner_FPGA_6124_01.exe\\FPGA PyScanner\\FPGA_PyScanner_01.vi"   # was: 06052023
exe_path        = "C:\\FPGA\\PyScanner_FPGA_6124_01\\PyScanner_FPGA_6124_01.exe"	
#VI_path         = "C:\\FPGA\\FPGA_PyScanner 092023 01\\FPGA_PyScanner 092023 01\\FPGA_PyScanner.exe\\FPGA PyScanner\\FPGA_PyScanner_01.vi"   # was: 06052023
#exe_path        = "C:\\FPGA\\FPGA_PyScanner 092023 01\\FPGA_PyScanner 092023 01\\FPGA_PyScanner.exe"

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




def blank_beam(blank_voltage = 5):
    FPGAscan.setcontrolvalue('set_AO3_V', blank_voltage) #set scan type to blank beam
    FPGAscan.setcontrolvalue('do_set_output_val', 1)
def unblank_beam():
    FPGAscan.setcontrolvalue('set_AO3_V', 0) #set scan type to unblank beam
    FPGAscan.setcontrolvalue('do_set_output_val', 1)
def read_blanker_voltage():
    return FPGAscan.getcontrolvalue('get_AO3_V')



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

def set_VO_custom(points, pixel_time, FPGA_framerate, HAADF_only = "False", count_time = None, blanker_voltage = None):
    
    if blanker_voltage is None:
        blanker_voltage = 3.3

    pixel_ts = int(pixel_time/FPGA_framerate) # number of FPGA  timesteps at each pixel
    trigger_length = int(pixel_ts*0.1) # duration of the pulse
    dead_time = int(pixel_ts*0.1) # duration of the "dead time" before the pulse
    if count_time is None:
        count_ts = pixel_ts-dead_time
    else:
        count_ts = int(count_time/FPGA_framerate)
    print(f"pixel_ts: {pixel_ts}, trigger_length: {trigger_length}, dead_time: {dead_time}")
    beam_pos = []
    AO2s = []
    AO3s = []
    
    for point in points:
        if point[0] < -2.5 or point[0] > 2.5 or point[1] < -2.5 or point[1] > 2.5:
            KeyError('invalid voltage')

        beam_pos += [[point[0],point[1]]]*pixel_ts
        if HAADF_only:
            AO2s += [0]*pixel_ts
            AO3s += [0]*pixel_ts
        else:
            AO2s += [0]*dead_time
            AO3s += [blanker_voltage]*dead_time

            # TODO: fine tune this for the "phase difference"

            AO2s += [3.3]*trigger_length
            AO2s += [0]*(pixel_ts-trigger_length-dead_time)
            AO3s += [0]*count_ts
            AO3s += [blanker_voltage]*(pixel_ts-dead_time-count_ts)
    AO3s[-1] = blanker_voltage # ensure the last point is blanked
        

    
    beam_pos = np.array(beam_pos)
    AO0s = beam_pos[:,0]
    AO1s = beam_pos[:,1]

    return AO0s, AO1s, AO2s, AO3s

def arm_FPGA(FPGAscan, *args):
    FPGAscan.setcontrolvalue('scan_type',0) #set scan type to user-defined scan
    



    FPGAscan.setcontrolvalue('UI_AO0_V',args[0].tolist())   
    FPGAscan.setcontrolvalue('UI_AO1_V',args[1].tolist())   
    FPGAscan.setcontrolvalue('UI_AO2_V',list(args[2]))   
    #FPGAscan.setcontrolvalue('do_set_output_val')
    if len(args) > 3:
        FPGAscan.setcontrolvalue('UI_AO3_V',list(args[3]))
    FPGAscan.setcontrolvalue('do_scan_update', 1)

    updating = True
    while (updating==True):
        updating = FPGAscan.getcontrolvalue('do_scan_update')


