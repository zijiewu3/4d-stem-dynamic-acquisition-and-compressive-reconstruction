
import time
import numpy as np
#import matplotlib.pyplot as plt
import win32com.client  
import os
import sys

from nion.utils import Registry
import json
#import torch
import time 
import win32com.client, pythoncom
import os




class FPGA_control:
    def __init__(self, vi, interactive, api, stem_controller):
        self.vi = vi
        self.interactive = interactive
        self.api = api
        self.stem_controller = stem_controller

    def park_at_position(self, AO0, AO1):
        self.vi.setcontrolvalue('set_AO0_V', AO0)
        self.vi.setcontrolvalue('set_AO1_V', AO1)
        self.vi.setcontrolvalue('do_set_output_val') # this needs to be tested
        
        #tic = time.time()
        while self.vi.getcontrolvalue("do_set_output_val"):
            continue
        #print(time.time()-tic)

        return self.vi.getcontrolvalue('AI0_V')[-1]

    
    def move_probe_to_position(self, AO0, AO1):
        line_scan_control_cluster = list(self.vi.getcontrolvalue('line_scan_control_cluster'))
        line_scan_control_cluster[2] = AO0
        line_scan_control_cluster[3] = AO1
        line_scan_control_cluster[4] = 10e-6
        self.vi.setcontrolvalue('line_scan_control_cluster',tuple(line_scan_control_cluster))
        self.vi.setcontrolvalue('do_probe_move_update', 1)
        updating = True
        while (updating==True):
            updating = self.vi.getcontrolvalue('do_probe_move_update')
        self.vi.setcontrolvalue('do_probe_move', 1)
        moving = True
        while (moving==True):
            moving = self.vi.getcontrolvalue('do_probe_move')


    def visit_position_series(self,AO0s, AO1s):
        #send vectors to PyScanner
        self.vi.setcontrolvalue('UI_AO0_V',list(AO0s))
        self.vi.setcontrolvalue('UI_AO1_V',list(AO1s))

        #update the scan parameters and wait until update is complete
        self.vi.setcontrolvalue('do_scan_update', 1)
        updating = True
        while (updating==True):
            updating = self.vi.getcontrolvalue('do_scan_update')
            
        #do scan and wait until scan is complete    
        self.vi.setcontrolvalue('do_scan', 1)
        scanning = True
        while (scanning==True):
            scanning = self.vi.getcontrolvalue('do_scan')


    def unblank(self):
        self.stem_controller.SetVal("C_Blank",0)
    
    def blank(self):
        self.stem_controller.SetVal("C_Blank",1)


class ronchi_acquisition:
    def __init__(self, camera, interactive, api, stem_controller):
        self.camera = camera
        self.interactive = interactive
        self.api = api
        self.stem_controller = stem_controller
        
    def acquire_next_frame(self):
        #if not self.camera.is_playing:
        #    frame_parameters = self.camera.get_frame_parameters()
            # adjust frame_parameters here if desired

        #    self.camera.start_playing(frame_parameters)
        #frame1 = self.camera.grab_next_to_start()[0]
        frame2 = self.camera.grab_next_to_finish()[0]

        return frame2
    
    def acquire_frame_series(self, num_frames):
        if self.camera.grab_sequence_prepare(num_frames):
            frames_list = self.camera.grab_sequence(num_frames)
            return frames_list


        


