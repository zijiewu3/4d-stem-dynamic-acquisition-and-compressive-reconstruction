
import numpy as np
from matplotlib import pyplot as plt
from live_data_tracker import contrast_stretch, SaveableFigureCanvas
from FPGA_utils import blank_beam, unblank_beam, arm_FPGA
from wrappers import HTTPParameterClient, download_latest_series, load_data
from acquisition_wrapper import process_binary_messages
import time
import requests
from gui_util import grab_time
import win32com.client, pythoncom
import os
#from pyscanner_cbed_acquisition import FPGA_control, ronchi_acquisition

#from nion.swift.Facade import API_1 as api



class rapid_cbed:
    def __init__(self):
        self.haadf = np.zeros((128, 128))
        self.cbed_position = [0, 0] # in pixel with relation to haadf
        self.cbed_series = None
        self.haadf_dim = 64 # in pixel
        self.haadf_exposure = 2e-6 # s
        self.cbed_wait = 0.1 # s
        self.cbed_exposure = 1e-4 #s
        self.ntriggers = 1
        self.images = [np.zeros((512, 1028))]
        self.blanker_voltage = 3.3 # V
        self.data_files = {}
        self.root = './'
        self.curr_haadf_dict = None
        self.curr_cbed_dict = None

        

        

        
        #rint('FPGAscan is', self.FPGAscan)

    def acquire_haadf(self):
        from acquisition_wrapper import acquisition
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
        FPGAscan = labview_og.getvireference(VI_path)
        blank_beam(self.blanker_voltage)
        haadf_array = []
        for ii in np.linspace(-2.5, 2.5, self.haadf_dim):
            for jj in np.linspace(-2.5, 2.5, self.haadf_dim):
                haadf_array.append([ii,jj])

        haadf_array = np.array(haadf_array)

        data, AO0s, AO1s, HAADF_image = acquisition(haadf_array, exposure_time = self.haadf_exposure, HAADF_only = True)
        
        haadf = {'data':HAADF_image,
                 'exposure_time':self.haadf_exposure,  
                 'timestamp': grab_time(format='readable'),
                 'type': 'HAADF',
                 'name': f"{len(self.data_files)}_HAADF_{grab_time(format='timestamp')}",
        }
        
        self.haadf = HAADF_image

        self.process_save(haadf)

    def acquire_cbed(self, filewriter = True, streaming = False):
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
        print(labview_og)

        self.FPGAscan        = labview_og.getvireference(VI_path)
    #     blank_beam(self.blanker_voltage)

        http = HTTPParameterClient(timeout=10)
  
        response = http.set_param('detector', 'trigger_mode', 'exts')
        print('trigger_mode', response)
        response = http.set_param('detector', 'ntrigger', int(self.ntriggers))
        print('ntrigger', response)
        response = http.set_param('detector', 'nimages', 1)
        print('nimages', response)

        exposure_time = self.cbed_exposure
        wait_time = self.cbed_wait
        if exposure_time < 2e-4:
            frame_time = 2.5e-4
        else:
            # note that currently the first 10% of the frame_time are dead time.
            frame_time = exposure_time * 1.25
        # try setting the frame_time of dectris a bit shorter for the frame dropping issue?
        response = http.set_param('detector', 'frame_time', frame_time/1.25*1.15) # the minimum allowed frame time seems to be 222 us (2e-4 s)
        response2 = http.set_param('detector', 'count_time', exposure_time) # this can  be as low as 5e-8 s (50 ns)
        print('count_time', response2)



        #print(response)
        #r = requests.put('http://10.42.41.10/detector/api/1.8.0/config/nimages', json={'value': 1})

        response = http.get_param('detector','ntrigger')
        print('ntrigger set to', response)

        headers = {
            "Content-Type": "application/json"
        }

        if filewriter:

            response = requests.put('http://10.42.41.10/filewriter/api/1.8.0/config/mode', json={'value':'enabled'}, headers=headers)
            print('fw response', response)
            response = requests.put('http://10.42.41.10/filewriter/api/1.8.0/config/nimages_per_file', json={'value': int(self.ntriggers+1)})
        
        if streaming:
            import zmq
            import threading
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
        
        x_voltage = self.cbed_position[1]/self.haadf.shape[1] * 5 - 2.5
        y_voltage = self.cbed_position[0]/self.haadf.shape[0] * 5 - 2.5
        AO0s, AO1s, AO2s, AO3s = self.set_up_VOs(x_voltage, y_voltage)

        print('AO lengths', len(AO0s), len(AO1s), len(AO2s), len(AO3s))

        AO0s = np.array(AO0s)
        AO1s = np.array(AO1s)
        AO2s = np.array(AO2s)
        AO3s = np.array(AO3s)

        arm_FPGA(self.FPGAscan, AO0s, AO1s, AO2s, AO3s)

        ### Run the scan
        response = http.arm_detector()
        print('arm_detector response', response)
        self.FPGAscan.setcontrolvalue('do_scan', 1)
        scanning = True
        scanning_tic = time.time()
        while (scanning==True):
            scanning = self.FPGAscan.getcontrolvalue('do_scan')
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
        


        AI0s = np.asarray(self.FPGAscan.getcontrolvalue('image_AI0'))

        ### download and process data
        
        if filewriter:
            latest_series, num_files = download_latest_series('http://10.42.41.10/data', './')
            datasets = load_data('.', latest_series, num_files)
        if streaming:
            datasets = [[process_binary_messages(msg) for msg in received_images[1:-1]]]

        data = datasets[0] if datasets else np.zeros((512, 1028))

        cbed = {
            "data": data,
            "x": x_voltage,
            "y": y_voltage,
            "exposure_time": self.cbed_exposure,
            'wait_time': self.cbed_wait,
            "timestamp": grab_time(format='readable'),
            "type": 'CBED',
            "haadf": self.haadf,
            "name": f"{len(self.data_files)}_CBED_{grab_time(format='timestamp')}",
        }

        self.images = data

        self.process_save(cbed)

        



        self.AO2s = np.asarray(AO2s)
        self.AO3s = np.asarray(AO3s)

#        labview_og.Quit()

        return datasets, AO0s, AO1s, AI0s
    

    def process_save(self, data):
        """
        Process and save the acquired data. Save the data dictionary as a pickle file.
        Add the data entry to the data_files dictionary.
        
        Parameters
        ----------
        data : dict
            The data dictionary containing 'data', 'x', 'y', 'exposure_time', 'timestamp', 'type', and 'name'.
        """
        import pickle
        from pathlib import Path
        file_name = f"{data['name']}.pkl"
        file_path = Path(self.root) / file_name
        with open(file_path, 'wb') as f:
            pickle.dump(data, f)
        
        self.data_files[data['name']] = data
        if data['type'] == 'CBED':
            self.curr_cbed_dict = data
        elif data['type'] == 'HAADF':
            self.curr_haadf_dict = data
        # remove the data entry from the dictionary to save memory
        self.data_files[data['name']].pop('data', None)  # Remove the 'data' key to save memory
        if data['type'] == 'CBED':
            self.data_files[data['name']].pop('haadf', None)  # Remove the 'haadf' key to save memory
        self.data_files[data['name']]['path'] = str(file_path)  # Store the file path instead
        print(f"Data saved to {file_path}")

        import json
        # Save the data_files dictionary to a JSON file
        json_file_path = Path(self.root) / "data_files.json"
        with open(json_file_path, 'w') as json_file:
            json.dump(self.data_files, json_file, indent=4)




    def set_up_VOs(self, x_voltage, y_voltage):
        FPGA_framerate_flag = self.FPGAscan.getcontrolvalue('data_rate')
        if FPGA_framerate_flag == 0:
            FPGA_framerate = 1e-6
        elif FPGA_framerate_flag == 1:
            FPGA_framerate = 1e-5
        elif FPGA_framerate_flag == 2:
            FPGA_framerate = 1e-4
        else:
            raise ValueError('Invalid FPGA framerate flag: {}'.format(FPGA_framerate_flag))
        
        print('FPGA framerate', FPGA_framerate, 's')
        # set output waveforms
        AO0s = []
        AO1s = []
        AO2s = []
        AO3s = []
        # a "stand-by" state
        AO0s += [x_voltage]*10
        AO1s += [y_voltage]*10
        AO2s += [0]*10 # no need to trigger
        AO3s += [self.blanker_voltage]*10 # blank beam for 10 timesteps
        for trigger_i in range(self.ntriggers):

            step_length = int(self.cbed_exposure/FPGA_framerate) # number of FPGA timesteps at each pixel
            wait_length = int(self.cbed_wait/FPGA_framerate) # number of FPGA timesteps to wait before next pixel
            AO0s += [x_voltage]*step_length
            AO0s += [x_voltage]*wait_length
            AO1s += [y_voltage]*step_length
            AO1s += [y_voltage]*wait_length

            AO2s += [3.3]*10
            AO2s += [0]*(step_length+wait_length-10)

            AO3s += [0]*step_length #unblank beam when acquiring
            AO3s += [self.blanker_voltage]*wait_length # blank beam when waiting
        return AO0s, AO1s, AO2s, AO3s