# -*- coding: utf-8 -*-
"""
Created on Thu Mar  6 12:41:14 2025

@author: Jacob Smith
"""
#%%
# multithreading libraries
import dask
from multiprocessing.pool import ThreadPool
dask.config.set(pool=ThreadPool(10)) # Number of CPU threads to work

# data loading/saving libraries
#import hyperspy.api as hs
import pickle
import os
import h5py

# Various data processing libraries
import time
import numpy as np
import skimage as ski
from sklearn import mixture
from sklearn.gaussian_process import GaussianProcessRegressor
from sklearn.gaussian_process.kernels import RBF, ConstantKernel as C
from scipy.interpolate import griddata
from sklearn.cluster import KMeans, AgglomerativeClustering
from sklearn.mixture import GaussianMixture
import cv2
from skimage.restoration import inpaint
from scipy.optimize import curve_fit, leastsq

# Import classes from local files



# GUI libaries
from PyQt6.QtWidgets import (
    QApplication)
import sys
import matplotlib.pyplot as plt

class dynamic_acquisition:
    
    def __init__(self):
        'data and metadata'
        self.nonsparse_data = []        
        self.exp_dataset = {}
        self.convenient_dataset = {}
        self.convenient_fft = {}
        self.meta_data = {}
        self.max_data_shape = [] # size of full 4D-STEM dataset FOVx,FOVy,kx,ky        
        
        'position history'
        self.acquired_positions = [] # -1 is no data at position, matrix multiplication flags unacquired positions as negative
        self.allowed_positions = [] # same size as acquired positions
        self.acquired_positions_history = []
        self.allowed_positions_history = []
        self.CBED_diff_history = []
        self.inpaint_CBED_diff_history = []
        self.get_pos_history = []
        self.banned_pos_history = []
        self.HAADF_history = []
        self.BF_images = []
        self.ADF_images = []
        self.inpaint_BF_images = []
        self.inpaint_ADF_images = []
        self.label_map_history = []
        self.com_map = {} # center of mass map for eels_center_of_mass quantification
                
        'dynamic acquisition parameters'
        self.experiment_type = 'synth'        
        self.spectral_type = 'cbed' # cbed or eels
        self.initial_step = 16 # must be power of 2
        self.final_step = 1 # can terminate early
        self.adjust_clustering_results = 1 # default is 1, change to adjust binning sensitivity
        self.clustering_components = 4 # components to cluster variation/significance
        self.FOV = [128,128] # field of view size in pixels, must be integers and determines maximum sampling rate
        self.plot = False # display data as acquired - slows everything down
        self.keep_experimental_data = True # may only be false if make_convenient_dataset is true
        self.make_convenient_dataset = False
        self.make_convenient_fft = False
        self.clustering_method = 'k_means' # 'k_means' , 'gmm', 'agglomerative'
        self.quant_method = 'cbed_abs_diff'
        self.feature_mode = 'variation' # 'variation' or 'locate'
        self.quant_source = 'exp'
        self.take_nonsparse = False

        # HAADF parameters
        self.take_HAADF = False
        self.haadf_exposure_time = 5e-5 # haadf time is independent of 4d-stem and is a separate scan
        self.haadf_FOV = [256,256] # pixels in haadf image

        # CBED parameters
        self.cbed_exposure_time = 5e-5 # dwell time in seconds
        self.crop_detector = [0, 512, 0, 512] # top,bottom,left,right
        self.rescale_detector = [128, 128] # rescaled detector size in pixels (kx,ky)

        # CBED integration parameters
        self.VDF_masks = []
        self.BF_range = [] # [r1,r2] in pixels
        self.ADF_range = [] # [r1,r2] in pixels
        self.cbed_center = [] # [cx,cy] if known, only used for fast visualizations, otherwise defaults to center of mass
        self.VDF_source = "conv" # use convenient dataset to speed up calculations or "exp" non-resized data
        
        # Acquisition parameters
        self.streaming = False # use streaming acquisition or not
        self.filewriter = True

        # EELS parameters
        self.eels_dispersion = 1 # eV/channel
        self.eels_offset = 0 # eV of first channel
        self.eels_bin = True # bin full detector in vertical dimension
        self.param_1d_gaussian = [50, 20, 1, 10, 'none'] # initial estimate of amplitude, center, sigma, background_length (channels), and string for background model (linear, power_law, or none) - doesn't really matter if initial estimate is wrong
        self.eels_feature_range = [-2, 2] # first and last values to search for feature within given in eV - don't select values outside of what's gathered

        '''
        establish acquisition variables (initial sampling rate vs. maximum sampling rate)
        '''
    
    def begin_experiment(self):
        self.acquired_positions = -1*np.ones(self.FOV) # -1 is no data at position, matrix multiplication flags unacquired positions as negative
        self.allowed_positions = np.ones(self.FOV) # same size
        self.current_step = self.initial_step
        self.last_CBED_diff_map = np.zeros(self.FOV) #designed to update with each round
        if self.experiment_type == 'experiments':
            from acquisition_wrapper import acquisition

        # initialize gui variables
        self.image_gui_custom_configs = [
            {"title": "Bright Field",        "colormap": "gray"},
            {"title": "Dark Field",          "colormap": "gray"},
            {"title": "Variation Map",       "colormap": "magma"},
            {"title": "Acquired Positions",  "colormap": "cividis"},
            {"title": "Inpainted Bright",    "colormap": "gray"},
            {"title": "Inpainted Dark",      "colormap": "gray"},
            {"title": "Inpainted Variation", "colormap": "magma"},
            {"title": "Attention Cluster",   "colormap": "inferno"},
        ]

        # Ensure all image lists have a default value
        self.BF_images.append(np.zeros(self.FOV))
        self.ADF_images.append(np.zeros(self.FOV))
        self.CBED_diff_history.append(np.zeros(self.FOV))
        self.acquired_positions_history.append(-1*np.ones(self.FOV))
        self.inpaint_BF_images.append(np.zeros(self.FOV))
        self.inpaint_ADF_images.append(np.zeros(self.FOV))
        self.inpaint_CBED_diff_history.append(np.zeros(self.FOV))
        self.allowed_positions_history.append(np.ones(self.FOV))
        self.label_map_history.append(np.zeros(self.FOV))
        
        # Define cbed shape
        self.exp_cbed_shape = [self.crop_detector[1] - self.crop_detector[0],self.crop_detector[3] - self.crop_detector[2]]
        self.conv_cbed_shape = self.rescale_detector

        # Define eels shape
        self.eels_shape = [self.crop_detector[1] - self.crop_detector[0],self.crop_detector[3] - self.crop_detector[2]]
        self.eels_energy_axis = np.arange(self.eels_shape[1])*self.eels_dispersion + self.eels_offset
        
        # Find and save indice range of feature location
        eels_feature_range_inds = [np.argmin(np.abs(self.eels_energy_axis - self.eels_feature_range[0])),np.argmin(np.abs(self.eels_energy_axis - self.eels_feature_range[1]))]
        self.eels_feature_inds = np.arange(eels_feature_range_inds[0],eels_feature_range_inds[1])        

        # check if flags make sense
        if self.quant_method == 'cepstral_abs_diff':
            self.quant_source == 'conv'
            self.make_convenient_dataset == True
            self.make_convenient_fft == True

            if len(self.crop_detector) == 0 or len(self.rescale_detector) == 0:
                print('Check detector crop and rescale variables.')

        if self.make_convenient_dataset == False: # cannot delete raw data if not instructed to make reshaped data
            self.keep_experimental_data = True

        # Check for obvious errors and fix basic variable mismatch
        if self.quant_source == 'conv':
            self.make_convenient_dataset == True

        if len(self.crop_detector) == 0:
                print('Check detector crop variables. Pixel range on detector to record must be stated.')

    def synth_experiment(self, path):
        # working as intended
        import hyperspy.api as hs
        self.full_dataset = hs.load(path, lazy = True)
        self.experiment_type = "synth"        
        self.exp_dataset = self.convert_array_to_dictionary(self.full_dataset.data.compute())
        self.max_data_shape = self.full_dataset.data.shape
        self.FOV = self.max_data_shape[0:2]

        # cropped and binned data - also makes fft's if necessary
        if self.make_convenient_dataset:
            self.reduce_dataset_size(self.exp_dataset)
        
    def convert_array_to_dictionary(self, data, dimoffset = [0,0]):
        # working as intended
        'dict def: keys {(x int, y int)}{"data": array at x,y, "x": x int, "y": y int}'
        
        data_dict = {}
        dims = np.array(data).shape # assume numpy array
        
        for i in range(dimoffset[0], dimoffset[0] + dims[0]):
            for j in range(dimoffset[1], dimoffset[1] + dims[1]):
                key_str = (i,j)
                data_dict[key_str] = {"data": data[i - dimoffset[0],j - dimoffset[1],...],"x": i, "y": j}
                
        return data_dict
    
    def convert_dictionary_to_array(self, data_dict, data_shape, dimoffset = [0,0]):
        # 4ddata_shape (x,y,kx,ky)
        # assume all dimensions of dictionary are known
        # shape of expected data is prior knowledge (no looping over dictionary to determine extent)
        # return data as array, where empty positions are assigned zeros
        
        data = np.zeros(data_shape)
        
        for i in data_dict:
            x = data_dict[i]['x'] - dimoffset[0]
            y = data_dict[i]['y'] - dimoffset[1]
            data[x,y,...] = data_dict[i]['data']            
        
        return data
    
    def reduce_dataset_size(self, data_dict):
        crop = self.crop_detector # top,bottom,left,right
        shape = self.rescale_detector # rescaled detector size in pixels (kx,ky) tuple

        for i in data_dict:
            if self.acquired_positions[i[0],i[1]] == -1: # only reduce data if not acquired, mainly for synth experiments
                continue
            img = data_dict[i]['data']
            # print('before resizing image at position: ', i, 'from shape:', img.shape, 'to shape:', shape)
            
            img = img[crop[0]:crop[1],crop[2]:crop[3]]
            # print('resizing image at position:', i, 'from shape:', img.shape, 'to shape:', shape)
            
            if self.exp_cbed_shape != self.conv_cbed_shape:
                img = cv2.resize(img,shape, interpolation=cv2.INTER_AREA)

            if self.spectral_type == 'eels' and self.eels_bin == True:
                img = np.sum(img, axis = 1)

            self.convenient_dataset[i] = {"data": img,"x": data_dict[i]['x'], "y": data_dict[i]['y']}

            if self.make_convenient_fft:
                self.convenient_fft[i] = {"data": self.fft_mod(img),"x": data_dict[i]['x'], "y": data_dict[i]['y']}

        return

    def make_rect_position_list(self, dimlength, dimoffset = [0,0]):
        # working as intended
        # generates complete position list to prepare dictionary compatible format        
        # dimlength = [4,4]
        # dimoffset = [0,0]        
        
        position_list = []
        for i in range(dimoffset[0],dimlength[0]+dimoffset[0]):
            for j in range(dimoffset[1],dimlength[1]+dimoffset[1]):
                key_str = (i,j)
                position_list.append(key_str)
                
        return position_list
    
    def get_data(self, position_list):
        '''
        Function does not check if data exists - write separate function for that
        Parameters
        ----------
        position_list : list
            dictionary List of positions containing two integers corresponding to scan locations to retrieve data from.
        '''
        data = []
        
        try:
            for i in position_list:
                data.append(self.exp_dataset[i]['data'])
        except KeyError:
            data.append(self.exp_dataset[position_list]['data'])
        return data

    def acquire_data(self, position_list, blanker_voltage = 3.3, exposure_time = 5e-5, take_HAADF = False):
        '''
        Parameters
        ----------
        position_list : list
            dictionary List of positions containing two integers corresponding to scan locations to retrieve data from.
        '''
        
        if self.experiment_type == 'synth':
            for i in position_list:
                x, y = self.exp_dataset[i]['x'], self.exp_dataset[i]['y']
                self.acquired_positions[x,y] = 1

            if self.make_convenient_dataset:
                self.reduce_dataset_size(self.exp_dataset)

        elif self.experiment_type == 'experiments':
            from acquisition_wrapper import acquisition
            fpga_position_list = []

            # range of possible voltages (-2.5 to 2.5 V) is related to integer values 
            for pos in position_list:
                fpga_position_list.append([int(pos[0])/self.FOV[0]*5-2.5, int(pos[1])/self.FOV[1]*5-2.5])
            
            if self.take_HAADF:
                haadf_array = []
                for ii in np.linspace(-2.5, 2.5, self.haadf_FOV[0]):
                    for jj in np.linspace(-2.5, 2.5, self.haadf_FOV[1]):
                        haadf_array.append([ii,jj])
                haadf_array = np.array(haadf_array)
                
                _, AO0s, AO1s, HAADF_image = acquisition(haadf_array, exposure_time = self.haadf_exposure_time, HAADF_only = True, blanker_voltage = blanker_voltage)

                self.HAADF_history.append(HAADF_image)


            datasets, AO0s, AO1s, AI0s = acquisition(fpga_position_list, exposure_time = self.cbed_exposure_time, blanker_voltage = blanker_voltage, streaming = self.streaming, filewriter = self.filewriter)
            assert np.sum([len(d) for d in datasets]) == len(position_list), f'number of CBED patterns does not match. {np.sum([len(d) for d in datasets])} != {len(position_list)}'
            ii = 0
            if len(position_list) != np.sum([len(ds) for ds in datasets]):
                KeyError('number of CBED patterns does not match')
            for dataset in datasets:
                for data in dataset:
                   
                    self.exp_dataset[position_list[ii]] = {}
                    if self.spectral_type == 'eels':
                        data_temp = data[:,::-1]
                    else:
                        data_temp = data
                    self.exp_dataset[position_list[ii]]['data'] = data_temp[self.crop_detector[0]:self.crop_detector[1],self.crop_detector[2]:self.crop_detector[3]]
                    
                    self.exp_dataset[position_list[ii]]['x'] = int(position_list[ii][0])
                    self.exp_dataset[position_list[ii]]['y'] = int(position_list[ii][1])
                    #x, y = self.exp_dataset[position_list[ii]]['x'], self.exp_dataset[position_list[ii]]['y']
                    self.acquired_positions[self.exp_dataset[position_list[ii]]['x'],self.exp_dataset[position_list[ii]]['y']] = 1
                    
                    if self.make_convenient_dataset:
                        img = data_temp
                        img = img[self.crop_detector[0]:self.crop_detector[1],self.crop_detector[2]:self.crop_detector[3]]
                        
                        if self.spectral_type == 'cbed' and self.exp_cbed_shape != self.conv_cbed_shape:
                            img = cv2.resize(img,self.rescale_detector, interpolation=cv2.INTER_AREA)
                        if self.spectral_type == 'eels' and self.eels_bin == True:
                            img = np.sum(img, axis = 0)
                            img = np.expand_dims(img, axis=0)

                        
                        self.convenient_dataset[position_list[ii]] = {"data": img,"x": int(position_list[ii][0]), "y": int(position_list[ii][1])}

                        if self.make_convenient_fft:
                            fft = self.fft_mod(img)
                            self.convenient_fft[position_list[ii]] = {"data": fft,"x": int(position_list[ii][0]), "y": int(position_list[ii][1])}
                    
                    ii += 1                
        
        self.get_pos_history.append(position_list)        
        
        return
    
    def get_pow2_pos(self, set_FOV = [], dimoffset = [0,0]):
        # retrieves pow2 step position list from full or selected FOV
        # dimoffset permits collection from square areas arbitrarily selected for sub-region scans
        
        pos_list = []
        
        # default is full FOV
        if not set_FOV:
            set_FOV = self.FOV
            
        for x in range(0 + dimoffset[0],set_FOV[0] + dimoffset[0],self.current_step):
            for y in range(0 + dimoffset[1],set_FOV[1] + dimoffset[1],self.current_step):
                if (self.allowed_positions[x,y]*self.acquired_positions[x,y] == -1): # -1 if not acquired and not forbidden, 0 if forbidden, 1 if already acquired but not forbidden
                    key_str = (x,y)    
                    pos_list.append(key_str)
            
        return pos_list
 
    def quant_acquired_data(self, r=1, dimoffset = [0,0], set_FOV = []):
        'update later to work with limited FOV for subscans'
        'presently only intended for quanting full FOV'
        # take measurements only at acquired positions that are not also forbidden positions
        update_inds = np.where((self.acquired_positions*self.allowed_positions) ==1) # returns list of valid positions to update
        
        'write new update_inds line to select specific FOV - all code beneath thereafter restricted to subset FOV'
        
        # run in parallel
        # st = time.time()
    
        dask_list = []
        if self.quant_method in ['cbed_abs_diff', 'cbed_log_diff', 'cepstral_abs_diff', 'predict_inter_diff', 'predict_gpr_diff']:
            for i in range(0,len(update_inds[0])):
                # Dask is generating a list of tasks to perform
                # print(i)
                task = dask.delayed(self.par_code_diff)(update_inds[0][i],update_inds[1][i],r)
                # Append the tasks to the to-do list
                dask_list.append(task)
        elif self.quant_method in ['eels_gaussian_fit', 'eels_cross_correlate', 'eels_background_slope','eels_center_of_mass']:
            for i in range(0,len(update_inds[0])):
                # Dask is generating a list of tasks to perform
                # print(i)
                task = dask.delayed(self.par_code_feature)(update_inds[0][i],update_inds[1][i])
                # Append the tasks to the to-do list
                dask_list.append(task)
        # Tell dask to run the planned tasks
        results = np.array(dask.compute(*dask_list))
        # print('parallel time:', time.time() - st, 'seconds')      
        
        # reshape results into useful format (update later for subscan FOV)
        # cbed_difference_map = np.zeros(self.acquired_positions.shape)
        diff_map = np.copy(self.CBED_diff_history[-1])
        
        diff_map[update_inds] = results
        self.last_CBED_diff_map = diff_map
        return
    
    def par_code_diff(self,i,j,r):
        ind_list = self.get_kernal_indices(i,j,r) 
        
        # list returned as array - this is correct - do not convert yet
          
        # not all positions are necessarily filled
        check_positions = self.acquired_positions[ind_list[:,0],ind_list[:,1]]        
        ind_list = check_positions * ind_list.T
        
        # ensure at least 2d
        if ind_list.ndim < 2:
            ind_list = ind_list.atleast_2d(ind_list)
        
        # remove negative indices - not sure if this happens
        ind_list[0,:] >= 0
        ind = (ind_list[0,:] >= 0) * (ind_list[1,:] >=0)
        ind_list = ind_list[:,ind].astype(int)
            
        if ind_list.any(): # check for orphaned positions
            # grab specific function to load (multiple in future?)
            if self.quant_method == 'cbed_abs_diff':
                CBED_diff_list = self.cbed_abs_diff(ind_list,i,j)
            elif self.quant_method == 'cbed_log_diff':
                CBED_diff_list = self.cbed_abs_diff(ind_list,i,j)
            elif self.quant_method == 'cepstral_abs_diff':
                CBED_diff_list = self.cepstral_abs_diff(ind_list,i,j)
            elif self.quant_method == 'predict_inter_diff':
                CBED_diff_list = self.predict_inter_diff(ind_list,i,j)
            elif self.quant_method == 'predict_gpr_diff':
                CBED_diff_list = self.predict_gpr_diff(ind_list,i,j)
        else:
            CBED_diff_list = 0 # do not update, orphaned position
        
        return CBED_diff_list

    def par_code_feature(self,i,j):
        # only set up for eels right now
        # spectra is always saved as 2d
        # select relevant data
        if self.quant_source == 'exp':
            spectra = self.exp_dataset[(i,j)]['data']

            spectra = np.sum(spectra, axis = 0) # axis = 0 should be vertical of detector along perpendicular to dispersion direction

        elif self.quant_source == 'conv':
            spectra = self.convenient_dataset[(i,j)]['data']

            
            spectra = np.sum(spectra, axis = 0) # axis = 0 should be vertical of detector along perpendicular to dispersion direction

        spectra_slice = spectra[self.eels_feature_inds]

        # EELS quant methods always bin data along Y axis before quant regardless of choice to bin experimental data or not
        if self.quant_method == 'eels_gaussian_fit':
            CBED_diff_list = self.eels_gaussian_fit(spectra_slice, self.param_1d_gaussian) 
        # elif self.quant_method == 'eels_cross_correlate':
        #     CBED_diff_list = self.eels_cross_correlate(spectra_slice,mask)
        elif self.quant_method == 'eels_background_slope':
            CBED_diff_list = self.eels_background_slope(spectra_slice)
        elif self.quant_method == 'eels_center_of_mass':
            CBED_diff_list, com_loc_x = self.eels_center_of_mass(spectra_slice, self.param_1d_gaussian)
            self.com_map[(i,j)] = com_loc_x
        else:
            CBED_diff_list = 0 # do not update, orphaned position
    
        return CBED_diff_list # lowest match locations get lowest feature score and get removed from consideration
                
    def cbed_abs_diff(self,ind_list,i,j):
        _, ind_len = ind_list.shape
        CBED_diff_list = np.zeros(ind_len)
        # only grab first CBED pattern once
        if self.quant_source == 'exp': # assumes in memory - change later for file reading
            CBED_1 = self.exp_dataset[(i,j)]['data']
            
            for k in range(0,ind_len):
                CBED_diff_list[k] = self.CBED_diff(CBED_1,
                                self.exp_dataset[(ind_list[0,k],ind_list[1,k])]['data'])
            CBED_diff_list = np.mean(CBED_diff_list)
        
        elif self.quant_source == 'conv':
            CBED_1 = self.convenient_dataset[(i,j)]['data']
            
            for k in range(0,ind_len):
                CBED_diff_list[k] = self.CBED_diff(CBED_1,
                                self.convenient_dataset[(ind_list[0,k],ind_list[1,k])]['data'])
            CBED_diff_list = np.mean(CBED_diff_list)
        
        return CBED_diff_list
    
    def cbed_log_diff(self,ind_list,i,j):
        _, ind_len = ind_list.shape
        CBED_diff_list = np.zeros(ind_len)
        # only grab first CBED pattern once
        CBED_1 = np.log10(self.convenient_dataset[(i,j)]['data'])
        
        for k in range(0,ind_len):
            CBED_diff_list[k] = self.CBED_diff(CBED_1,
                            np.log10(self.convenient_dataset[(ind_list[0,k],ind_list[1,k])]['data']))
        CBED_diff_list = np.mean(CBED_diff_list)
        
        return CBED_diff_list
    
    def cepstral_abs_diff(self,ind_list,i,j):
        _, ind_len = ind_list.shape
        fft_diff_list = np.zeros(ind_len)
        # only grab first CBED pattern once
        # must always be convenient source (cropped and rescaled)
        fft_1 = self.convenient_fft[(i,j)]['data']
        
        for k in range(0,ind_len):
            fft_2 = np.copy(self.convenient_fft[(ind_list[0,k],ind_list[1,k])]['data'])
            max = np.max(fft_2)
            max_ind = np.where(fft_2 == max)
            fft_2[max_ind] = 0 # center pixel messes up difference measurements

            fft_diff_list[k] = self.CBED_diff(fft_1,fft_2)
        fft_diff_list = np.mean(fft_diff_list)
        
        return fft_diff_list
    
    def predict_inter_diff(self,ind_list,i,j):
        _, ind_len = ind_list.shape

        # only grab first CBED pattern once
        # use convenient source (cropped and rescaled)
        acq_cbed = self.norm(self.convenient_dataset[(i,j)]['data'])
        Ri = np.zeros(ind_len)
        CBED_p = np.zeros(acq_cbed.shape)
        
        # find radially averaged sum
        # CBED_p = (Ri*CBEDi)/sum(Ri)
        for k in range(0,ind_len):
            Ri[k] = np.sqrt((i-ind_list[0,k])**2 + (j-ind_list[1,k])**2)
            CBED_p = CBED_p + Ri[k]*self.norm(self.convenient_dataset[(ind_list[0,k],ind_list[1,k])]['data'])

        CBED_p = CBED_p/np.sum(Ri)
        CBED_inter_diff = np.mean(np.abs(acq_cbed-CBED_p))
        
        return CBED_inter_diff

    def predict_gpr_diff(self,ind_list,i,j):
        _, ind_len = ind_list.shape
        # grab first CBED pattern
        # must always be convenient source (cropped and rescaled)
        acq_cbed = self.convenient_dataset[(i,j)]['data']
        
        X_train = []
        cbed_train = []

        for k in range(0,ind_len):
            cbed_train.append(np.array(self.convenient_dataset[(ind_list[0,k],ind_list[1,k])]['data']).flatten())
            X_train.append(ind_list[:,k])

        gpr = GaussianProcessRegressor(kernel=C(1.0) * RBF(length_scale=0.5))
        gpr.fit(X_train, cbed_train)

        pred_cbed = gpr.predict(np.array([[i,j]])).reshape(acq_cbed.shape)

        pred_gpr_diff = np.mean(np.abs(acq_cbed-pred_cbed))
        
        return pred_gpr_diff

    def eels_gaussian_fit(self, slice, param_1d_gaussian):
        # assumes 1d input data
        amplitude, center, sigma, background_length, model = param_1d_gaussian # keeping variables straightforward
        slice_inds = np.arange(len(slice))

        # remove background
        if model == 'linear':
            # linear background, checks front and back of slice for background
            y = np.concatenate((slice[:background_length],slice[-background_length:]))
            x = np.concatenate((slice_inds[0:background_length],slice_inds[-background_length:]))
            m,b = np.polyfit(x, y, 1)

            slice_background = m*slice_inds + b
            slice_adj = slice - slice_background

        elif model == 'power_law':
            # power law background, considers only front of slice

            def power_law(x, a, b):
                return a * (x ** b)

            y = np.array(slice[0:background_length])
            x = np.array(slice_inds[0:background_length])
            
            try:
                popt, pcov = curve_fit(power_law, x, y)
                a, b = popt
            except RuntimeError:
                p = 0 # nothing found, assume no signal
                return p
            

            slice_background = power_law(slice_inds, a, b)
            slice_adj = slice - slice_background

        elif model == 'none':
            slice_adj = slice

        var = amplitude, center, sigma

        def Gaussian1D(amplitude, center,sigma):
            """ Returns a 1D Gaussian function with input parameters. """
            def Gauss1D(x) :
                return amplitude*np.exp(-(((x-center)/sigma)**2)/2)
            
            return Gauss1D

        def FitGauss1D(slice,var):

            def errfun(var):
                return np.ravel(Gaussian1D(*var)(*np.indices(slice.shape)) - slice)

            p, success = leastsq(errfun, var)

            return p,success
        
        p, success = FitGauss1D(slice_adj, var)

        return p[0] # corresponds to amplitude of 1d gaussian

    def eels_center_of_mass(self, slice, param_1d_gaussian):
        # assumes 1d input data
        noise_threshold, center, radius, background_length, model = param_1d_gaussian # keeping variables straightforward
        slice_inds = np.arange(len(slice))

        # remove background
        if model == 'linear':
            # linear background, checks front and back of slice for background
            y = np.concatenate((slice[:background_length],slice[-background_length:]))
            x = np.concatenate((slice_inds[0:background_length],slice_inds[-background_length:]))
            m,b = np.polyfit(x, y, 1)

            slice_background = m*slice_inds + b
            slice_adj = slice - slice_background

        elif model == 'power_law':
            # power law background, considers only front of slice

            def power_law(x, a, b):
                return a * (x ** b)

            y = np.array(slice[0:background_length])
            x = np.array(slice_inds[0:background_length])
            
            try:
                popt, pcov = curve_fit(power_law, x, y)
                a, b = popt
            except RuntimeError:
                p = 0 # nothing found, assume no signal
                return p
            

            slice_background = power_law(slice_inds, a, b)
            slice_adj = slice - slice_background

        elif model == 'none':
            slice_adj = slice

        # threshold slice to remove noise
        slice_adj[slice_adj < noise_threshold] = noise_threshold # set noise threshold to zero

        # calculate center of mass
        total_intensity = np.sum(slice_adj[center-radius:center+radius])
        cx = np.sum(slice_inds[center-radius:center+radius] * slice_adj[center-radius:center+radius]) / total_intensity
        cx_val = slice_adj[int(cx)] # value at center of mass
        if cx < center-radius or cx > center+radius:
            print('Center of mass is outside of the expected range. Check background subtraction.')
            return 0,0

        return cx_val, cx

    def eels_background_slope(self, slice):
        slice_inds = np.arange(len(slice))
        # find background slope
        m,b = np.polyfit(slice_inds, slice, 1)
        return m
    
    def eels_cross_correlate(self, slice, mask):
        # mask must be generated outside of function
        # not intended for immediate use
        # function just takes the sum of the cross-correlated mask and slice - effectively showing where the mask is best descriptive of slice
        x = np.arange(len(slice))
        y = slice
        val = np.sum(np.correlate(x - np.mean(x), y - np.mean(y), mode='full'))
        return val
    
    def get_kernal_indices(self,i,j,r, shape = 'circle', set_FOV = []):
        # i, j - center of kernal
        # r - kernal radius
        # shape - kernal shape (circle or square)
        
        # prevent out of bounds errors
        if not set_FOV:
            i_max, j_max = self.FOV
        else:
            i_max, j_max = set_FOV
        
        # st = time.time()
        # check for boundary conditions
        if i-r < 0:
            if i + r >= i_max:
                x = np.arange(0,i_max)
            else:
                x = np.arange(0,i+r+1)
        elif i+r >= i_max:
            x = np.arange(i-r,i_max)
        else:
            x = np.linspace(i-r,i+r,2*r+1)
        if j-r < 0:
            if j + r >= j_max:
                y = np.arange(0,j_max)
            else:
                y = np.arange(0,j+r+1)
        elif j+r >= j_max:
            y = np.arange(j-r,j_max)
        else:
            y = np.linspace(j-r,j+r,2*r+1)            
        
        if shape == 'circle':
            # find all indices within r
            xx,yy = np.meshgrid(x,y)
            rr = np.sqrt((xx-i)**2+(yy-j)**2).T # fixes errors
            rr_ind = np.argwhere((rr<=r) & (rr!=0))
            rr_ind[:,0] = rr_ind[:,0] + i - r
            rr_ind[:,1] = rr_ind[:,1] + j - r
        
        elif shape == 'square':
            # find all indices within r
            xx,yy = np.meshgrid(x,y)
            rr = np.sqrt((xx-i)**2+(yy-j)**2).T # fixes errors
            rr_ind = np.argwhere(rr!=0)
            rr_ind[:,0] = rr_ind[:,0] + i - r
            rr_ind[:,1] = rr_ind[:,1] + j - r
            
        # fix negative indice boundary condition
        if np.any(rr_ind[:,0] < 0):
            rr_ind[:,0] -= np.amin(rr_ind[:,0])
        if np.any(rr_ind[:,1] < 0):
            rr_ind[:,1] -= np.amin(rr_ind[:,1])
        
        # print('test time:', (time.time() - st)*1000, 'milliseconds')
        # add weights in future
        
        return rr_ind
    
    def norm(self,arr):
        normarr = (arr - np.amin(arr))/(np.amax(arr) - np.amin(arr))
        return normarr

    # compare patterns via normalized difference 
    def CBED_diff(self,cbed1,cbed2):
        diff = self.norm(cbed1) - self.norm(cbed2)
        err = np.mean(np.abs(diff))
        return err
    
    def gpr_inpaint(self, image, mask):
        # mask is a boolean array (originally false = present)
        # Display the original image
        # plt.subplot(1, 2, 1)
        # plt.title('Original Image with Missing Values')
        # plt.imshow(image, cmap='gray')
        # plt.axis('off')

        # Prepare data for GPR
        # Create a grid of coordinates
        x, y = np.indices(image.shape)

        # Flatten the image and mask
        x_flat = x.flatten()
        y_flat = y.flatten()
        image_flat = image.flatten()
        mask = ~mask.flatten() #flip true and false


        # Select indices where values are present and where they are missing
        X_present = np.vstack((x_flat[mask], y_flat[mask])).T
        y_present = image_flat[mask]

        # Prepare points to predict (the locations of the missing values)
        X_missing = np.vstack((x_flat[~mask], y_flat[~mask])).T

        # Define the GPR model with a kernel
        kernel = C(1.0, (1e-3, 1e3)) * RBF(length_scale=1.0, length_scale_bounds=(1e-2, 1e2))
        gpr = GaussianProcessRegressor(kernel=kernel)

        # Fit the model to the present data
        gpr.fit(X_present, y_present)

        # Predict the missing values
        y_missing = gpr.predict(X_missing)

        # Fill in the missing values in the original image
        image_filled = image.flatten()
        image_filled[~mask] = y_missing
        image_filled = image_filled.reshape(image.shape)

        # Display the inpainted image
        # plt.subplot(1, 2, 2)
        # plt.title('Inpainted Image using GPR')
        # plt.imshow(image_filled, cmap='gray')
        # plt.axis('off')

        # plt.show()
        return image_filled
    
    def image_inpainting(self, image, mask):
        """
        Inpaint the given image where the mask is True (or 1).

        Parameters:
        - image: 2D numpy array of the image data.
        - mask: 2D numpy array of the same shape as image, 
                with True (or 1) where inpainting is needed.
        
        Returns:
        - inpainted_image: 2D numpy array with inpainted regions.
        """
        # Get the indices of the known values
        y_indices, x_indices = np.indices(image.shape)
        known_indices = mask == False  # known pixels (not NaN)
        
        known_x = x_indices[known_indices]
        known_y = y_indices[known_indices]
        known_values = image[known_indices]+1e-5  # known pixel values
        
        # Create a grid for interpolation
        grid_x, grid_y = np.meshgrid(np.arange(image.shape[1]), np.arange(image.shape[0]))
        
        # Perform interpolation using griddata
        try:
            inpainted_values = griddata(
                (known_x, known_y), 
                known_values, 
                (grid_x, grid_y), 
                method='cubic'
            )
        except ValueError as e:
            raise ValueError("Interpolation failed. Ensure that the input data is suitable for interpolation.") from e
            print("Interpolation error:", e)
            # Fallback to nearest neighbor if cubic fails
            inpainted_values = griddata(
                (known_x, known_y), 
                known_values, 
                (grid_x, grid_y), 
                method='nearest'
            )
        
        # Fill in the missing values according to the mask
        inpainted_image = np.where(mask, inpainted_values, image)
        
        # fix edge condition
        # st = time.time()
        inpainted_image = inpaint.inpaint_biharmonic(inpainted_image, ~np.isfinite(inpainted_image))
        # print('edge condition time:', time.time() - st, 'seconds')

        return inpainted_image

    def cluster_uncertainty(self,image_result, components = 3):
        method = self.clustering_method

        data = image_result[np.where(self.allowed_positions == 1)].reshape(-1,1) # prevents prior regions of disinterest from being considered
       
        clustering_data = data # bypass histogram binning

        st = time.time()
        if method == 'k_means':
            model = KMeans(n_clusters=components, random_state=0)
            labels = model.fit_predict(clustering_data)
        elif method == 'gmm':
            model = GaussianMixture(n_components=components, random_state=0)
            labels = model.fit_predict(clustering_data)
        elif method == 'agglomerative':
            model = AgglomerativeClustering(n_clusters=components)
            labels = model.fit_predict(clustering_data)
        else:
            print('Invalid method declared.')

        print(method + ' clustering time:', (time.time() - st), 'seconds')
        
        # non-histogram code
        label_map = np.zeros(self.FOV)
        for i in range(components):
            print('Component:' + str(i+1))
            min_val = np.min(clustering_data[np.where(labels == i)])
            print('Min Val: ' + str(min_val))
            max_val = np.max(clustering_data[np.where(labels == i)])
            print('Max Val: ' + str(max_val))
            label_map_ind = (image_result >= min_val) & (image_result <= max_val)
            label_map[label_map_ind] = i + 1

        lowest_error_component = labels[np.where(clustering_data == np.min(clustering_data))[0]]
        # just grab first value
        print('Lowest value component is: ' + str(lowest_error_component+1))
        interest_image = np.copy(image_result)
        trim_below = np.max(clustering_data[np.where(labels == lowest_error_component[0])])
        forbidden_ind = np.where(image_result <= trim_below)
        interest_image[forbidden_ind] = 0

        self.label_map_history.append(label_map)

        if self.plot:

            plt.figure(figsize=(12, 5))
            plt.subplot(1, 3, 1)
           
            # no histogram binning (make color coded map in future?)
            plt.scatter(range(1,len(clustering_data)+1), clustering_data,  c=labels, s=100, cmap='viridis', edgecolor='k')
            plt.title('Clustering')
            plt.xlabel('Measurement Count')
            plt.ylabel('Error Quantification')

            plt.subplot(1,3,2)
            plt.imshow(image_result)
            plt.title('Quantified Error Map')

            plt.subplot(1,3,3)
            plt.imshow(interest_image)
            plt.title('Region of Disinterest')

            plt.tight_layout()
            plt.show()

        return labels, forbidden_ind
    
    def fft_mod(self, cbed):
        # returns the shifted modulus of the fft
        return np.abs(np.fft.fftshift(np.fft.fft2(cbed)))
    
    def make_eels_VDF(self, pos_list):
        # conv or exp data source        
        # make masks if they don't exist
        self.checkVDFEELSmasks()

        # make base images
        if not self.BF_images:
            BF = np.zeros((self.FOV[0],self.FOV[1]))
            ADF = np.copy(BF)
        else:
            BF = np.copy(self.BF_images[-1]) # get last version
            ADF = np.copy(self.ADF_images[-1]) # get last version

        # sum data
        for pos in pos_list:
            if self.VDF_source == "conv":
                cbed = self.convenient_dataset[pos]['data']
            elif self.VDF_source == "exp":
                cbed = self.exp_dataset[pos]['data']

            
            
            # Should always be 2d

            # if cbed.ndim < 2:
            #     cbed = cbed.atleast_2d(cbed)
                        
            # Update VDF images
            BF[pos[0],pos[1]] = np.sum(cbed[self.VDF_masks[0].astype(bool)])
            ADF[pos[0],pos[1]] = np.sum(cbed[self.VDF_masks[1].astype(bool)])
        
        self.BF_images.append(BF)
        self.ADF_images.append(ADF)

        # Inpaint images
        self.inpaint_BF_images.append(self.image_inpainting(BF,BF == 0))
        self.inpaint_ADF_images.append(self.image_inpainting(ADF,ADF == 0))
        
        return
    
    def checkVDFEELSmasks(self):
        # create virtual detector masks if they don't exist
        if not self.VDF_masks:
            print("No masks found in desired range")

            # Make BF mask
            self.VDF_masks.append(self.genVDFEELSMask(self.BF_range[0],self.BF_range[1]))
            print(f'First mask generated between {self.BF_range[0]} and {self.BF_range[1]} eV.')
            # Make ADF mask
            self.VDF_masks.append(self.genVDFEELSMask(self.ADF_range[0],self.ADF_range[1]))   
            print(f'Second mask generated between {self.ADF_range[0]} and {self.ADF_range[1]} eV.')

        return self.VDF_masks
    
    def genVDFEELSMask(self, ev1 = 0 , ev2 = 1):
        # make rectangular annulus masks for basic virtual detectors
    
        if self.VDF_source == "conv":
            cbed = self.convenient_dataset
                
        elif self.VDF_source == "exp":
            cbed = self.exp_dataset
        a_key = list(cbed.keys())[0]
        print('test', a_key)
        a_cbed = cbed[a_key]['data']

        mask = np.zeros(a_cbed.shape)

        eels_mask_range_inds = [np.argmin(np.abs(self.eels_energy_axis - ev1)),np.argmin(np.abs(self.eels_energy_axis - ev2))]  
        
        mask[:,eels_mask_range_inds[0]:eels_mask_range_inds[1]] = 1
                
        return mask
    
    def make_VDF(self, pos_list):
        # conv or exp data source
        if not self.BF_range and self.ADF_range:
            raise ValueError("No collection angles specified to construct VDF. Append to VDF_range.")
        
        # make masks if they don't exist
        self.checkVDFmasks()

        # make base images
        if not self.BF_images:
            BF = np.zeros((self.FOV[0],self.FOV[1]))
            ADF = np.copy(BF)
        else:
            BF = np.copy(self.BF_images[-1]) # get last version
            ADF = np.copy(self.ADF_images[-1]) # get last version

        # sum data
        for pos in pos_list:
            if self.VDF_source == "conv":
                cbed = self.convenient_dataset[pos]['data']
            elif self.VDF_source == "exp":
                cbed = self.exp_dataset[pos]['data']
            
            # Update VDF images
            BF[pos[0],pos[1]] = np.sum(cbed[self.VDF_masks[0].astype(bool)])
            ADF[pos[0],pos[1]] = np.sum(cbed[self.VDF_masks[1].astype(bool)])
        
        self.BF_images.append(BF)
        self.ADF_images.append(ADF)

        # Inpaint images
        self.inpaint_BF_images.append(self.image_inpainting(BF,BF == 0))
        self.inpaint_ADF_images.append(self.image_inpainting(ADF,ADF == 0))
    
    def checkVDFmasks(self):
        # create virtual detector masks if they don't exist
        if not self.VDF_masks:
            print("No masks found in desired range")
            # generate pacbed with all collected data so far to maximize available counts
            
            if self.VDF_source == "conv" and self.make_convenient_dataset:
                pacbed = np.zeros(self.conv_cbed_shape, dtype = float) # avoiding overflow errors with uintN data types
                for key in self.convenient_dataset:
                    data = self.convenient_dataset[key]['data']
                    pacbed = pacbed + data

            else:
                pacbed = np.zeros(self.exp_cbed_shape, dtype = float) # avoiding overflow errors with uintN data types
                for key in self.exp_dataset:
                    data = self.exp_dataset[key]['data']
                    pacbed = pacbed + data
            
            if self.cbed_center:
                # allow user to predetermine if desired
                [cx, cy] = self.cbed_center
            else:
                # Calculate the center of mass
                total_mass = np.sum(pacbed)
                
                if total_mass == 0:
                    # Check if nonsense/beam blanked
                    raise ValueError("Sum of signals is zero. No data acquired in dictionary. Check if beam is blanked.")
                
                # Get the coordinates
                y_coords, x_coords = np.indices(pacbed.shape)
                
                # Calculate the weighted sum of coordinates
                cx = np.sum(x_coords * pacbed) / total_mass
                cy = np.sum(y_coords * pacbed) / total_mass               

            # Make BF mask
            self.VDF_masks.append(self.genVDFMask(pacbed, cx, cy, self.BF_range[0],self.BF_range[1]))
            print(f'BF mask generated between {self.BF_range[0]} and {self.BF_range[1]} at {cx}, {cy}.')
            # Make ADF mask
            self.VDF_masks.append(self.genVDFMask(pacbed, cx, cy, self.ADF_range[0],self.ADF_range[1]))   
            print(f'ADF mask generated between {self.ADF_range[0]} and {self.ADF_range[1]} at {cx}, {cy}.')

        return self.VDF_masks

    
    def genVDFMask(self, cbed, cx, cy, ri = 0 , ro = np.inf):
        # make annular masks for basic virtual detectors
        X = cbed.shape[0]
        Y = cbed.shape[1]
        
        xran = np.linspace(int(-X/2), int(X/2), X)
        yran = np.linspace(int(-Y/2), int(Y/2), Y)
        
        mask = np.ones((Y,X))

        x,y = np.meshgrid(xran,yran)
        
        d = np.sqrt((x-cx+(X-1)/2)**2+(y-cy+(Y-1)/2)**2)
    
        # outer limit
        mask = mask * (d<=ro)
        # inner limit
        mask = mask * (d>=ri)
        
        return mask

    def take_full_dataset(self, frequency, blanker_voltage, streaming=False, filewriter=True):
        longer_array = []    
        from acquisition_wrapper import acquisition
        for i in np.linspace(-2.5, 2.5, frequency):
            for j in np.linspace(-2.5, 2.5, frequency):
                longer_array.append([i,j])

        datasets, AO0s, AO1s, AI0s = acquisition(points = longer_array, exposure_time = self.cbed_exposure_time, 
                                                 streaming=self.streaming, filewriter=self.filewriter, blanker_voltage = blanker_voltage)
        self.nonsparse_data = datasets
        return datasets

    def save_to_file(self, filename):
        # save 4d-stem dictionaries as .h5 files

        # save fully acquired dataset
        if self.nonsparse_data:
            nonsparse_filename = filename + "_nonsparse.h5"
            with h5py.File(nonsparse_filename, 'w') as h5f:
                for i in range(len(self.nonsparse_data)):
                
                    group = h5f.create_group(f"f{i}")  # Create a group using tuple elements
                    group.create_dataset("data", data=self.nonsparse_data[i], compression='gzip')
                    
        # save sparse dataset
        if self.exp_dataset:
            sparse_filename = filename + "_sparse.h5"
            with h5py.File(sparse_filename, 'w') as h5f:
                for key, value in self.exp_dataset.items():
                    group = h5f.create_group(f"{key[0]}_{key[1]}")  # Create a group using tuple elements
                    group.create_dataset("data", data=value["data"], compression='gzip')
                    group.create_dataset("x", data=value["x"])
                    group.create_dataset("y", data=value["y"])
        # save sparse convenient dataset
        if self.convenient_dataset:
            sparse_convenient_filename = filename + "_sparse_convenient.h5"
            with h5py.File(sparse_convenient_filename, 'w') as h5f:
                for key, value in self.convenient_dataset.items():
                    group = h5f.create_group(f"{key[0]}_{key[1]}")  # Create a group using tuple elements
                    group.create_dataset("data", data=value["data"], compression='gzip')
                    group.create_dataset("x", data=value["x"])
                    group.create_dataset("y", data=value["y"])

        # delete 4d-stem dictionaries in class function (avoid forcing user to load everything into memory)
        del self.nonsparse_data; del self.exp_dataset; del self.convenient_dataset
        
        # fixes bug
        if self.experiment_type == 'synth':
            del self.full_dataset

        # save class function without 4dstem data
        class_filename = filename + ".pkl"
        with open(class_filename, 'wb') as file:
            pickle.dump(self, file)

def load_from_file(filename): 
    # Filename is a root name with branching additional files that may exist alongside of it. 
    # This is intentional to let data be shared easily in many .h5 files.

    def file_exists(file_path):
        return os.path.exists(file_path)
    
    def load_data_from_h5(filename):
        # returns complete dictionary in lazy fashion
        loaded_dict = {}
        with h5py.File(filename, 'r') as h5f:
            for key in h5f.keys():
                x, y = map(int, key.split('_'))  # Convert the key back to a tuple
                loaded_dict[(x, y)] = {
                    "data": h5f[f"{key}/data"][()],  # Load the actual numpy array
                    "x": h5f[f"{key}/x"][()],
                    "y": h5f[f"{key}/y"][()],
                }
        return loaded_dict
    
    flags = {} # show if file exists
    dictionary_objects = {} # saved as dictionaries, not arrays - in event class does not exist

    # Load Class Structure
    if file_exists(filename + ".pkl"):
        print("File found. Loading class structure and available 4D-STEM data.")
        # class exists
        flags["Class"] = {"Exists": True}
        # load class
        with open(filename + ".pkl", 'rb') as file:
            dictionary_objects['object'] = pickle.load(file)
    else:
        print("File not found. Class structure cannot be loaded. Defaulting to attempting to locate 4D-STEM datasets.")
        flags["Class"] = {"Exists": False}
    
    print('step done')

    # Load Nonsparse Data
    if file_exists(filename + "_nonsparse.h5"):
        flags["nonsparse"] = {"Exists": True}
        print("Nonsparse dataset found. File will be loaded into dictionary.")
        dictionary_objects["nonsparse"] = load_data_from_h5(filename + "_nonsparse.h5")
    else:
        print("Nonsparse data not found.")
        flags["nonsparse"] = {"Exists": False}

    # Load Sparse Data
    if file_exists(filename + "_sparse.h5"):
        flags["sparse"] = {"Exists": True}
        print("Sparse dataset found. File will be loaded into dictionary.")
        dictionary_objects["sparse"] = load_data_from_h5(filename + "_sparse.h5")
    else:
        print("Sparse data not found.")
        flags["sparse"] = {"Exists": False}

    # Load Sparse Convenient Data
    if file_exists(filename + "_sparse_convenient.h5"):
        flags["sparse_convenient"] = {"Exists": True}
        print("Sparse convenient dataset found. File will be loaded into dictionary.")
        dictionary_objects["sparse_convenient"] = load_data_from_h5(filename + "_sparse_convenient.h5")
    else:
        print("Sparse convenient data not found.")
        flags["sparse_convenient"] = {"Exists": False}

    print(flags)

    return [flags, dictionary_objects]
#%%
def run_experiment(self):
    sparse.current_step = sparse.initial_step
    while sparse.current_step >= sparse.final_step:
        print('step size is ' + str(sparse.current_step))
        
        st = time.time()
        # get new data    
        pos_list = sparse.get_pow2_pos() # grab full FOV for present step size
        print('time to make position list:', (time.time() - st)*1000, 'milliseconds')
        st = time.time()
        sparse.acquire_data(pos_list) # get data for present step size
        print('time to acquire data:', (time.time() - st)*1000, 'milliseconds')
        st = time.time()

        if sparse.spectral_type == 'cbed':
            sparse.make_VDF(pos_list) # generate virtual images and inpaint them
            print('time to make virtual detector images:', (time.time() - st)*1000, 'milliseconds')
        else:
            sparse.make_eels_VDF(pos_list)
            print('time to make virtual detector images:', (time.time() - st)*1000, 'milliseconds')

        if sparse.take_HAADF:
            fig = plt.figure()
            plt.imshow(sparse.HAADF_history[-1])
            ax = fig.gca()
            ax.set_title('HAADF')
            
        # CBED mean(diff) map - updates sparse.last_CBED_diff_map - helps for multiple iterations
        st = time.time()
        sparse.quant_acquired_data(sparse.current_step)
        print('time to quant data:', (time.time() - st)*1000, 'milliseconds')
        
        # inpaint unacquired positions
        st = time.time()
        absent_positions = sparse.acquired_positions == -1    
        image_result = sparse.image_inpainting(sparse.last_CBED_diff_map, absent_positions)
        print('inpaint time:', time.time() - st, 'seconds')
        
        # record progress
        sparse.CBED_diff_history.append(np.copy(sparse.last_CBED_diff_map))
        sparse.inpaint_CBED_diff_history.append(np.copy(image_result))
        sparse.acquired_positions_history.append(np.copy(sparse.acquired_positions))
        sparse.allowed_positions_history.append(np.copy(sparse.allowed_positions))    

        if self.experiment_type == 'synth':
            time.sleep(8) #mimic a slow acquisition process
        
        # remove least interesting positions
        labels, forbidden_ind = sparse.cluster_uncertainty(image_result, components= sparse.clustering_components)
        sparse.allowed_positions[forbidden_ind] = 0 
        
        # forbidden indices are frozen in quant over future rounds but allowed will be updated if existing

        # move to next step level
        sparse.current_step = int(sparse.current_step/2)

#%%
if __name__ == "__main__":
    #%% Prepare Acquisition Variables

    # Initiate Class
    sparse = dynamic_acquisition() # Don't change this name. You don't save data with this name.
    sparse.experiment_type = 'synth' # 'experiments' to acquire data. 'synth' to load generic 4d-stem datasets.

    # HAADF acquisition variables
    sparse.take_HAADF = False
    sparse.haadf_exposure_time = 2e-5 # seconds
    sparse.haadf_FOV = [256,256]

    # CBED acquisition variables
    sparse.FOV = [128, 128] # overwritten during synthetic experiments
    sparse.make_convenient_dataset = True
    sparse.make_convenient_fft = False
    sparse.crop_detector = [0, 132, 0, 132] # top,bottom,left,right
    sparse.rescale_detector = (128,128) # pixels
    sparse.cbed_exposure_time = 1e-3 # seconds

    # adjust VDF 4D-STEM range
    sparse.BF_range = [0,15] # In pixels
    sparse.ADF_range = [25, np.inf] # In pixels
    sparse.VDF_source = 'exp' # 'exp' or 'conv'

    # adjust dynamic sampling variables
    sparse.initial_step = 8 # must be power of 2
    sparse.quant_method = 'cbed_log_diff'
    sparse.quant_source = 'conv'
    sparse.adjust_clustering_results = 1
    sparse.clustering_method = 'k_means'
    sparse.plot = True

    # Take nonsparse dataset (proof of concept verification)
    sparse.take_nonsparse = False # Note, currently assumes same FOV as sparse dataset and square

    # Synthetic Experiment Option
    if sparse.experiment_type == 'synth':
        # Note this is old method to load from generic numpy array.
        st = time.time()
        filepath = "D:\\code\\compressive sensing\\acquisition\\data\\"
        fname = filepath + "nasicon_crop_crop.hspy" # .npy
        sparse.synth_experiment(fname)
        print('load time:', time.time() - st, 'seconds')

    # Prepare experiment environment
    sparse.begin_experiment()

    #%% full loop
    sparse.current_step = sparse.initial_step
    while sparse.current_step >= sparse.final_step:
        print('step size is ' + str(sparse.current_step))
        
        st = time.time()
        # get new data    
        pos_list = sparse.get_pow2_pos() # grab full FOV for present step size
        print('time to make position list:', (time.time() - st)*1000, 'milliseconds')
        st = time.time()
        sparse.acquire_data(pos_list) # get data for present step size
        print('time to acquire data:', (time.time() - st)*1000, 'milliseconds')
        st = time.time()

        if sparse.spectral_type == 'cbed':
            sparse.make_VDF(pos_list) # generate virtual images and inpaint them
            print('time to make virtual detector images:', (time.time() - st)*1000, 'milliseconds')

        if sparse.take_HAADF:
            fig = plt.figure()
            plt.imshow(sparse.HAADF_history[-1])
            ax = fig.gca()
            ax.set_title('HAADF')
            
        # CBED mean(diff) map - updates sparse.last_CBED_diff_map - helps for multiple iterations
        st = time.time()
        sparse.quant_acquired_data(sparse.current_step)
        print('time to quant data:', (time.time() - st)*1000, 'milliseconds')
        
        # inpaint unacquired positions
        st = time.time()
        absent_positions = sparse.acquired_positions == -1    
        image_result = sparse.image_inpainting(sparse.last_CBED_diff_map, absent_positions)
        print('inpaint time:', time.time() - st, 'seconds')
        
        # record progress
        sparse.CBED_diff_history.append(np.copy(sparse.last_CBED_diff_map))
        sparse.inpaint_CBED_diff_history.append(np.copy(image_result))
        sparse.acquired_positions_history.append(np.copy(sparse.acquired_positions))
        sparse.allowed_positions_history.append(np.copy(sparse.allowed_positions))    
        
        # remove least interesting positions
        labels, forbidden_ind = sparse.cluster_uncertainty(image_result, components=sparse.clustering_components)
        sparse.allowed_positions[forbidden_ind] = 0 
        
        # forbidden indices are frozen in quant over future rounds but allowed will be updated if existing

        # move to next step level
        sparse.current_step = int(sparse.current_step/2)

    # Acquire full dataset of region
    if sparse.take_nonsparse:
        sparse.take_full_dataset(sparse.FOV[0])
    print('done')
    #%% Show example CBED
    fig = plt.figure()
    plt.figure(figsize=(8, 5))
    plt.subplot(1, 2, 1)
    plt.imshow(np.log10(sparse.exp_dataset[(64,64)]['data']))
    plt.subplot(1, 2, 2)
    plt.imshow(np.log10(sparse.convenient_dataset[(64,64)]['data']))


    #%% save data as .h5 and .pkl files
    savename = 'nasicon_crop_crop_test'
    sparse.save_to_file(savename)

    # %%
