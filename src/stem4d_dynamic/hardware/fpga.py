import os
import time

import numpy as np
import win32com.client

APP_NAME = "PyScanner01.Application"
VI_PATH = "C:\\FPGA\\PyScanner_FPGA_6124_01\\PyScanner_FPGA_6124_01.exe\\FPGA PyScanner\\FPGA_PyScanner_01.vi"
EXE_PATH = "C:\\FPGA\\PyScanner_FPGA_6124_01\\PyScanner_FPGA_6124_01.exe"

_fpga_scan = None


def get_fpga_scan(app_name=APP_NAME, vi_path=VI_PATH, exe_path=EXE_PATH):
    global _fpga_scan
    if _fpga_scan is not None:
        return _fpga_scan

    try:
        labview = win32com.client.Dispatch(app_name)
    except Exception:
        os.startfile(exe_path)
        time.sleep(5)
        labview = win32com.client.Dispatch(app_name)

    _fpga_scan = labview.getvireference(vi_path)
    return _fpga_scan



def blank_beam(blank_voltage = 5):
    fpga_scan = get_fpga_scan()
    fpga_scan.setcontrolvalue('set_AO3_V', blank_voltage) #set scan type to blank beam
    fpga_scan.setcontrolvalue('do_set_output_val', 1)
def unblank_beam():
    fpga_scan = get_fpga_scan()
    fpga_scan.setcontrolvalue('set_AO3_V', 0) #set scan type to unblank beam
    fpga_scan.setcontrolvalue('do_set_output_val', 1)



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


