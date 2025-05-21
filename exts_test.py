import time
import numpy as np
import matplotlib.pyplot as plt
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
import requests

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


def automated(dim, pixel_time, frame_time, count_time):

    FPGA_framerate = 1/100000
    app_name        = "PyScanner01.Application"
    VI_path         = "C:\\FPGA\\FPGA_PyScanner 092023 01\\FPGA_PyScanner 092023 01\\FPGA_PyScanner.exe\\FPGA PyScanner\\FPGA_PyScanner_01.vi"   # was: 06052023
    exe_path        = "C:\\FPGA\\FPGA_PyScanner 092023 01\\FPGA_PyScanner 092023 01\\FPGA_PyScanner.exe"  		

    #set up and connect fpga
    #torch.cuda.empty_cache()

    #interactive 	= api_broker.get_interactive(version='~1.0')
    #api 			= api_broker.get_api(version='~1.0')
    #stem_controller = Registry.get_component("stem_controller")
    #scan 			= stem_controller.scan_controller
    #camera          = api.get_hardware_source_by_id("orca_camera", "1") # is this dectris? need to double check
    #window 	        = api.application.document_windows[0]


    #put in the code setting up dectris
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
    r = requests.put('http://10.42.41.10/detector/api/1.8.0/config/ntrigger', json={'value': dim*dim+10})

    r = requests.put('http://10.42.41.10/detector/api/1.8.0/config/frame_time', json={'value': frame_time})
    r = requests.put('http://10.42.41.10/detector/api/1.8.0/config/count_time', json={'value': count_time})

    headers = {
        "Content-Type": "application/json"
    }

    response = requests.put('http://10.42.41.10/filewriter/api/1.8.0/config/mode', json={'value':'enabled'}, headers=headers)
    print('fw response', response)


    try:
        labview_og = win32com.client.Dispatch(app_name)
    except Exception as e:
        # exe_path = 'E:\\FPGA 04192023\\STEM FPGA\\builds\\BEPyAE.exe' # this is not called pyscanner, but still *opens* pyscanner (in addition to the BEPs ui) # og C:\\Users\\sjz\\Dropbox (ORNL)\\0 FPGA PyScanner\\FPGA PyScanner 120222 01\\builds\\PyScanner_01.exe'
        os.startfile(exe_path)
        time.sleep(5) # Why?
        labview_og = win32com.client.Dispatch(app_name)
    # labview_og      = win32com.client.Dispatch(app_name)


    #dim = 128
    FPGAscan        = labview_og.getvireference(VI_path)
    # scan_window = live_library_items(api, '4DSTEM_dynamic', window, dim)
    
    arm = requests.put('http://10.42.41.10/detector/api/1.8.0/command/arm', json={})
    print('armed',arm)



    pixel_ts = int(pixel_time/FPGA_framerate)
    trigger_length = int(pixel_ts*0.1)
    dead_time = int(pixel_ts*0.05)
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

    print(AO0s.shape, AO1s.shape, len(AO2s))
    
    #put in the code setting up AO0s to AO2s

    FPGAscan.setcontrolvalue('scan_type',0) #set scan type to user-defined scan

    FPGAscan.setcontrolvalue('UI_AO0_V',AO0s.tolist())   
    FPGAscan.setcontrolvalue('UI_AO1_V',AO1s.tolist())   
    FPGAscan.setcontrolvalue('UI_AO2_V',AO2s)   
    #FPGAscan.setcontrolvalue('do_set_output_val')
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

    arm = requests.put('http://10.42.41.10/detector/api/1.8.0/command/disarm', json={})
    print('disarm',arm)


    image_AI0 = np.matrix.transpose(np.asarray(FPGAscan.getcontrolvalue('image_AI0')))
    image_AI1 = np.matrix.transpose(np.asarray(FPGAscan.getcontrolvalue('image_AI1')))

    return image_AI0, image_AI1
AI0, AI1 = automated(dim=128, pixel_time=0.001, frame_time=0.0008, count_time=0.0008)