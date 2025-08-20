import requests
import json
import re
import os
from urllib.parse import urljoin
from collections import defaultdict
import h5py
import numpy as np
import hdf5plugin
import time
from wrappers import *
from FPGA_utils import *
import matplotlib.pyplot as plt
import threading
import zmq

import ast


def process_binary_messages(received_image):
    import lz4.block
    dtype_dict = {
        'uint8': np.uint8,
        'uint16': np.uint16,
    }
    msg = received_image[1]
    msg_str = msg.decode('utf-8')
    msg_dict = ast.literal_eval(msg_str)
    data_type = dtype_dict[msg_dict["type"]]
    data_shape = msg_dict["shape"]
    compressed_data = lz4.block.decompress(received_image[2], uncompressed_size=data_shape[1]*data_shape[0]*data_type().itemsize)
    arr = np.frombuffer(compressed_data, dtype=data_type).reshape(data_shape[1], data_shape[0])
    return arr

def acquisition(points, exposure_time, HAADF_only = False, filewriter = True, streaming = False, blanker_voltage = 3.3):
    from FPGA_utils import blank_beam, unblank_beam
    #dim = 50
    #exposure_time = 5e-5 # s
    ### FPGA initialization block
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
    ### set up detector and fw
    http = HTTPParameterClient(timeout=10)
    response = http.get_param('detector','ntrigger')
    print('ntrigger response', response)
    response = http.set_param('detector', 'trigger_mode', 'exts')
    print('trigger_mode', response)
    response = http.set_param('detector', 'ntrigger', len(points))
    print('ntrigger', response)
    response = http.set_param('detector', 'nimages', 1)
    print('nimages', response)
    if exposure_time < 2e-4:
        frame_time = 2.5e-4
    else:
        # note that currently the first 10% of the frame_time are dead time.
        frame_time = exposure_time * 1.25
    # setting DECTRIS's frame time to be slightly smaller than the FPGA frame time now (1.15x vs 1.25x). See if this helps with the frame dropping issue?
    response = http.set_param('detector', 'frame_time', frame_time/1.25*1.15) # the minimum allowed frame time seems to be 222 us (2e-4 s)
    response2 = http.set_param('detector', 'count_time', exposure_time) # this can  be as low as 5e-8 s (50 ns)
    print('count_time', response2)



    #print(response)
    #r = requests.put('http://10.42.41.10/detector/api/1.8.0/config/nimages', json={'value': 1})

    response = http.get_param('detector','ntrigger')
    print('ntrigger response', response)

    headers = {
        "Content-Type": "application/json"
    }

    if filewriter:

        print('filewriter enabled')

        response = requests.put('http://10.42.41.10/filewriter/api/1.8.0/config/mode', json={'value':'enabled'}, headers=headers)
        print('fw response', response)
        response = requests.put('http://10.42.41.10/filewriter/api/1.8.0/config/nimages_per_file', json={'value': int(len(points)+1)})
    
    if streaming:
        response = requests.put('http://10.42.41.10/stream/api/1.8.0/config/mode', json={'value':'enabled'}, headers=headers)
        print('streaming response', response)
        received_images = []
        
        stop_event = threading.Event()
        def worker_thread(received_images, stop_event):
            
            
            context = zmq.Context()
            socket = context.socket(zmq.PULL)
            socket.connect("tcp://10.42.41.10:9999")  # Connect to the producer

            while not stop_event.is_set():
                try:
                    data = socket.recv_multipart(flags=zmq.NOBLOCK)  # Receive a bytes message
                except zmq.Again:
                    continue
                received_images.append(data)
                

                
                # image_array = np.frombuffer(data, dtype=np.float32).reshape(256, 256)  # Convert back to the original shape
                # print("Worker received image with shape:", image_array.shape)

                # Store the received image
                # received_images.append(image_array)
        thread = threading.Thread(target=worker_thread, args=(received_images,stop_event))
        thread.start()

            




    ### set up FPGA
    # 
    FPGA_framerate_flag = FPGAscan.getcontrolvalue('data_rate')
    if FPGA_framerate_flag == 0:
        FPGA_framerate = 1e-6
    elif FPGA_framerate_flag == 1:
        FPGA_framerate = 1e-5
    elif FPGA_framerate_flag == 2:
        FPGA_framerate = 1e-4
    else:
        raise ValueError('Invalid FPGA framerate flag: {}'.format(FPGA_framerate_flag))
    
    print('FPGA framerate', FPGA_framerate, 's')

    if not HAADF_only:
        AO0s, AO1s, AO2s, AO3s = set_VO_custom(points, pixel_time = frame_time, FPGA_framerate = FPGA_framerate, 
                                     HAADF_only = HAADF_only, count_time = exposure_time,blanker_voltage = blanker_voltage)
    else:
        AO0s, AO1s, AO2s, AO3s = set_VO_custom(points, pixel_time = exposure_time, FPGA_framerate = FPGA_framerate, 
                                     HAADF_only = HAADF_only, count_time = exposure_time, blanker_voltage = blanker_voltage)
        FPGAscan.setcontrolvalue('N_image_pixels', int(np.sqrt(points.shape[0]))) # set the number of pixels in the image to the number of points

    
    
    print('AO lengths', len(AO0s), len(AO1s), len(AO2s), len(AO3s))
    


    arm_FPGA(FPGAscan, AO0s, AO1s, AO2s, AO3s)

    ### Run the scan
    response = http.arm_detector()
    FPGAscan.setcontrolvalue('do_scan', 1)
    scanning = True
    scanning_tic = time.time()
    while (scanning==True):
        scanning = FPGAscan.getcontrolvalue('do_scan')
    scanning_toc = time.time()
    print('scanning took', scanning_toc - scanning_tic, 'seconds')
    
    # not doing this for now for GUI threading issues
    #blank_beam(blanker_voltage)
    time.sleep(0.5)
    response = http.disarm_detector()
    time.sleep(3)
    if streaming:
        stop_event.set()
        print('stop event set')
        thread.join()
        print('thread joined')
    


    AI0s = np.asarray(FPGAscan.getcontrolvalue('image_AI0'))

    ### download and process data
    if not HAADF_only:
        if filewriter:
            latest_series, num_files = download_latest_series('http://10.42.41.10/data', './')
            datasets = load_data('.', latest_series, num_files)
        if streaming:
            datasets = [[process_binary_messages(msg) for msg in received_images[1:-1]]]

            
    else: 
        datasets = None

    return datasets, AO0s, AO1s, AI0s


#    print(datasets)
#    for dataset in datasets:
#        for data in dataset[:10]:
#            fig = plt.figure()
#            plt.imshow(np.log10(data), vmin=0, vmax=20)
