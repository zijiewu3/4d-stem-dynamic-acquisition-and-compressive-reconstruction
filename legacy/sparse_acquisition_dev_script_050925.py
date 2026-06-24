# -*- coding: utf-8 -*-
"""
Created on Thu Mar  6 12:41:14 2025

@author: Jacob Smith
"""
#%%
import numpy as np
import time
# import hyperspy.api as hs
import cv2
from skimage.restoration import inpaint
import dask
from multiprocessing.pool import ThreadPool
import skimage as ski
from sklearn import mixture
import matplotlib.pyplot as plt
# Number of CPU threads to work
dask.config.set(pool=ThreadPool(10))
import pickle
from acquisition_wrapper import acquisition
from sklearn.gaussian_process import GaussianProcessRegressor
from sklearn.gaussian_process.kernels import RBF, ConstantKernel as C
from scipy.interpolate import griddata

from sklearn.cluster import KMeans, AgglomerativeClustering
from sklearn.mixture import GaussianMixture

class dynamic_acquisition:
    
    def __init__(self):
        'data and metadata'
        self.nonsparse_data = []
        self.experiment_type = []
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
        
        
        'adjustable acquisition parameters'
        self.exposure_time = 5e-5 # dwell time in seconds
        self.initial_step = 16 # must be power of 2
        self.adjust_clustering_results = 1 # default is 1, change to adjust binning sensitivity
        self.FOV = [] # field of view size in pixels, must be integers and determines maximum sampling rate
        self.plot = False # display data as acquired - slows everything down
        self.make_convenient_dataset = False
        self.make_convenient_fft = False
        self.crop_detector = [] # top,bottom,left,right
        self.rescale_detector = [] # rescaled detector size in pixels (kx,ky)
        self.quant_method = 'cbed_abs_diff'
        self.quant_source = 'exp'
        self.take_HAADF = False
        
        '''
        establish acquisition variables (initial sampling rate vs. maximum sampling rate)
        '''

    
    def begin_experiment(self):
        self.acquired_positions = -1*np.ones(self.FOV) # -1 is no data at position, matrix multiplication flags unacquired positions as negative
        self.allowed_positions = np.ones(self.FOV) # same size
        self.current_step = self.initial_step
        self.last_CBED_diff_map = np.zeros(self.FOV) #designed to update with each round

        # check if flags make sense
        if self.quant_method == 'cepstral_abs_diff':
            self.quant_source == 'conv'
            self.make_convenient_dataset == True
            self.make_convenient_fft == True

            if len(self.crop_detector) == 0 or len(self.rescale_detector) == 0:
                print('Check detector crop and rescale variables.')

        if self.quant_source == 'conv':
            self.make_convenient_dataset == True

    def synth_experiment(self, path):
        # working as intended
        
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
            img = data_dict[i]['data']
            img = img[crop[0]:crop[1],crop[2]:crop[3]]
            img = cv2.resize(img,shape, interpolation=cv2.INTER_AREA)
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

    def acquire_data(self, position_list, exposure_time = 5e-5, take_HAADF = False):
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

        elif self.experiment_type == 'experiments':
            fpga_position_list = []

            # range of possible voltages (-2.5 to 2.5 V) is related to integer values 
            for pos in position_list:
                fpga_position_list.append([int(pos[0])/self.FOV[0]*5-2.5, int(pos[1])/self.FOV[1]*5-2.5])
            
            if self.take_HAADF:
                haadf_array = []
                for ii in np.linspace(-2.5, 2.5, 128):
                    for jj in np.linspace(-2.5, 2.5, 128):
                        haadf_array.append([ii,jj])
                haadf_array = np.array(haadf_array)
                
                _, AO0s, AO1s, HAADF_image = acquisition(haadf_array, exposure_time = 1e-5, HAADF_only = True)

                self.HAADF_history.append(HAADF_image)


            datasets, AO0s, AO1s, AI0s = acquisition(fpga_position_list, self.exposure_time, streaming = True, filewriter = False)
            assert np.sum([len(d) for d in datasets]) == len(position_list), 'number of CBED patterns does not match'
            ii = 0
            if len(position_list) != np.sum([len(ds) for ds in datasets]):
                KeyError('number of CBED patterns does not match')
            for dataset in datasets:
                for data in dataset:
                   
                    self.exp_dataset[position_list[ii]] = {}
                    self.exp_dataset[position_list[ii]]['data'] = data
                    self.exp_dataset[position_list[ii]]['x'] = int(position_list[ii][0])
                    self.exp_dataset[position_list[ii]]['y'] = int(position_list[ii][1])
                    #x, y = self.exp_dataset[position_list[ii]]['x'], self.exp_dataset[position_list[ii]]['y']
                    self.acquired_positions[self.exp_dataset[position_list[ii]]['x'],self.exp_dataset[position_list[ii]]['y']] = 1
                    
                    if self.make_convenient_dataset:
                        img = data
                        img = img[self.crop_detector[0]:self.crop_detector[1],self.crop_detector[2]:self.crop_detector[3]]
                        img = cv2.resize(img,self.rescale_detector, interpolation=cv2.INTER_AREA)
                        self.convenient_dataset[position_list[ii]] = {"data": img,"x": int(position_list[ii][0]), "y": int(position_list[ii][1])}

                        if self.make_convenient_fft:
                            fft = self.fft_mod(img)
                            self.convenient_fft[position_list[ii]] = {"data": fft,"x": int(position_list[ii][0]), "y": int(position_list[ii][1])}
                    
                    ii += 1
                
        
        self.get_pos_history.append(position_list)

        if self.make_convenient_dataset:
            self.reduce_dataset_size(self.exp_dataset)
        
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
 
    def quant_acquired_data(self, r, dimoffset = [0,0], set_FOV = []):
        'update later to work with limited FOV for subscans'
        'presently only intended for quanting full FOV'
        # take measurements only at acquired positions that are not also forbidden positions
        update_inds = np.where((self.acquired_positions*self.allowed_positions) ==1) # returns list of valid positions to update
        
        'write new update_inds line to select specific FOV - all code beneath thereafter restricted to subset FOV'
        
        # run in parallel
        # st = time.time()
    
        dask_list = []
        for i in range(0,len(update_inds[0])):
            # Dask is generating a list of tasks to perform
            # print(i)
            task = dask.delayed(self.par_code_diff)(update_inds[0][i],update_inds[1][i],r)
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
        
        return CBED_diff_list;
    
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
        
        return rr_ind;
    
    def norm(self,arr):
        normarr = (arr - np.amin(arr))/(np.amax(arr) - np.amin(arr))
        return normarr;

    # compare patterns via normalized difference 
    def CBED_diff(self,cbed1,cbed2):
        diff = self.norm(cbed1) - self.norm(cbed2)
        err = np.mean(np.abs(diff))
        return err;
    
    def gpr_inpaint(self, image, mask):
        # mask is a boolean array (originally false = present)
        # Display the original image
        plt.subplot(1, 2, 1)
        plt.title('Original Image with Missing Values')
        plt.imshow(image, cmap='gray')
        plt.axis('off')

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
        plt.subplot(1, 2, 2)
        plt.title('Inpainted Image using GPR')
        plt.imshow(image_filled, cmap='gray')
        plt.axis('off')

        plt.show()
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
        known_values = image[known_indices]  # known pixel values
        
        # Create a grid for interpolation
        grid_x, grid_y = np.meshgrid(np.arange(image.shape[1]), np.arange(image.shape[0]))
        
        # Perform interpolation using griddata
        inpainted_values = griddata(
            (known_x, known_y), 
            known_values, 
            (grid_x, grid_y), 
            method='cubic'
        )
        
        # Fill in the missing values according to the mask
        inpainted_image = np.where(mask, inpainted_values, image)
        
        # fix edge condition
        # st = time.time()
        inpainted_image = inpaint.inpaint_biharmonic(inpainted_image, ~np.isfinite(inpainted_image))
        # print('edge condition time:', time.time() - st, 'seconds')

        return inpainted_image

    def plot_step_results(self,image_result,absent_positions):
        fig, axs = plt.subplots(1,3, figsize=(12, 4))
        axs[0].hist(image_result, bins = 100)
        axs[1].imshow(absent_positions, cmap = 'PuRd')
        axs[2].imshow(image_result, cmap = 'viridis')
        plt.show()
        
    def cluster_uncertainty(self,image_result, method = 'k_means', components = 3):
        data = image_result[np.where(self.allowed_positions == 1)].reshape(-1,1) # prevents prior regions of disinterest from being considered

        # # Create a histogram from the data
        # bins = np.linspace(np.min(data), np.max(data), 100) 
        # hist_counts, bin_edges = np.histogram(data, bins=bins)

        # # Prepare the data for clustering: use bin centers and their respective counts
        # bin_centers = (bin_edges[:-1] + bin_edges[1:]) / 2  # Get the centers of each bin
        # clustering_data = np.column_stack((bin_centers, hist_counts))  # Shape (n_bins, 2)

        # # Only keep bins with non-zero counts to perform clustering
        # non_zero_indices = hist_counts > 0
        # clustering_data = clustering_data[non_zero_indices]  # Keep only bins with counts
        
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

        print(method + ' clustering time:', (time.time() - st), 'seconds')
        
        # fix wrap around condition for histogram binning
        # if labels[0] == labels[-1]:
        #     other_inds = np.where(labels != labels[0])
        #     next_ind = other_inds[0][0]
        #     # print(next_ind)
        #     next_ind_val = labels[next_ind]
        #     # print(next_ind_val)
        #     labels[0:next_ind] = next_ind_val
        #     # print(labels)
        #     print('wrap around condition prevented')

        # Histogram Code
        # interest_image = np.copy(image_result)
        # next_ind = np.where(labels != labels[0])
        # trim_below = clustering_data[next_ind[0][0],0]
        # forbidden_ind = np.where(image_result < trim_below)
        # interest_image[forbidden_ind] = 0 

        # non-histogram code
        for i in range(components):
            print('Component:' + str(i))
            print('Min Val: ' + str(np.min(clustering_data[np.where(labels == i)])))
            print('Max Val: ' + str(np.max(clustering_data[np.where(labels == i)])))

        lowest_error_component = labels[np.where(clustering_data == np.min(clustering_data))[0]]
        # just grab first value
        print('Lowest value component is: ' + str(lowest_error_component))
        interest_image = np.copy(image_result)
        trim_below = np.max(clustering_data[np.where(labels == lowest_error_component[0])])
        forbidden_ind = np.where(image_result <= trim_below)
        interest_image[forbidden_ind] = 0 

        if self.plot:

            plt.figure(figsize=(12, 5))
            plt.subplot(1, 3, 1)
            # histogram binning
            # plt.scatter(clustering_data[:, 0], clustering_data[:, 1], c=labels, s=100, cmap='viridis', edgecolor='k')
            # plt.xlabel('Bin Center')
            # plt.ylabel('Counts')
            
            # no histogram binning (make color coded map in future?)
            plt.scatter(range(1,len(clustering_data)+1), clustering_data,  c=labels, s=100, cmap='viridis', edgecolor='k')
            plt.title('Clustering on Histogram')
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
        # reduces the shifted modulus of the fft
        return np.abs(np.fft.fftshift(np.fft.fft2(cbed)))
    
    def save_to_file(self, filename):
        with open(filename, 'wb') as file:
            pickle.dump(self, file)
            
    def load_from_file(filename):
        with open(filename, 'rb') as file:
            return pickle.load(file)
    def take_full_dataset(self, frequency, streaming=False, filewriter=True):
        longer_array = []    
        from acquisition_wrapper import acquisition
        for i in np.linspace(-2.5, 2.5, frequency):
            for j in np.linspace(-2.5, 2.5, frequency):
                longer_array.append([i,j])

        datasets, AO0s, AO1s, AI0s = acquisition(points = longer_array, exposure_time = self.exposure_time, 
                                                 streaming=streaming, filewriter=filewriter)
        self.nonsparse_data = datasets
        return datasets
        
           
#%%    Get test data working
import time
st = time.time()
# filepath = "D:\\code\\compressive sensing\\acquisition\\data\\"
# fname = filepath + "nasicon_crop_crop.hspy" # .npy
sparse = dynamic_acquisition()
sparse.take_HAADF = True
sparse.make_convenient_dataset = True
sparse.make_convenient_fft = False
sparse.crop_detector = [50, 450, 550, 950] # top,bottom,left,right
sparse.rescale_detector = (128,128) # pixels
sparse.FOV = [128, 128] # overwritten during synthetic experiments
sparse.exposure_time = 1e-3

# only pick one of these
sparse.experiment_type = 'experiments'
#sparse.synth_experiment(fname)


print('load time:', time.time() - st, 'seconds')

# # f4d_crop = sparse.full_dataset.inav[0:64,0:64]
# # f4d_crop.save("D:\\code\\compressive sensing\\acquisition\\data\\nasicon_crop_crop.hspy")

#%% set up calculations
sparse.initial_step = 8 # must be power of 2
sparse.adjust_clustering_results = 1
sparse.plot = True
sparse.quant_method = 'cbed_log_diff'
sparse.quant_source = 'conv'
#sparse.max_data_shape = [128,128]

#%% run experiment
sparse.begin_experiment()

# #%% data retrieval example
# # st = time.time()
# # test_shape = [4,4,132,132]
# # test_offset = [4,4]
# # test_pos = sparse.make_rect_position_list(test_shape[0:2],test_offset) # makes rectangular list, positions can be arbitrary list though
# # test_get_pos = sparse.acquire_data(test_pos) # arbitrary list shape accepted - can be random set of acceptable coordinates
# # test_pos_data = sparse.convert_dictionary_to_array(test_get_pos, test_shape, test_offset) # returns rectangular N-d array - assumes user knows shape and offset
# # test_retrieve_data = sparse.get_data(test_pos)
# # print('test time:', (time.time() - st)*1000, 'milliseconds')

#%% full loop
sparse.current_step = sparse.initial_step
while sparse.current_step >= 1:
    print('step size is ' + str(sparse.current_step))
    
    st = time.time()
    # update history of available positions    
    sparse.acquired_positions_history.append(np.copy(sparse.acquired_positions))
    sparse.allowed_positions_history.append(np.copy(sparse.allowed_positions))
    sparse.CBED_diff_history.append(np.copy(sparse.last_CBED_diff_map)) # need to initialize this
    # get new data    
    pos_list = sparse.get_pow2_pos() # grab full FOV for present step size
    sparse.acquire_data(pos_list) # get data for present step size
    
    print('test time:', (time.time() - st)*1000, 'milliseconds')

    if sparse.take_HAADF:
        fig = plt.figure()
        plt.imshow(sparse.HAADF_history[-1])
        ax = fig.gca()
        ax.set_title('HAADF')
        
    # CBED mean(diff) map - updates sparse.last_CBED_diff_map - helps for multiple iterations
    sparse.quant_acquired_data(sparse.current_step)
    
    print('test time:', (time.time() - st)*1000, 'milliseconds')
    
    # show before infilling    
    if sparse.plot:
        fig = plt.figure()
        plt.imshow(sparse.last_CBED_diff_map)
        plt.show()
    
        print('test time:', (time.time() - st)*1000, 'milliseconds')
    
    st = time.time()
    
    # inpaint unacquired positions
    absent_positions = sparse.acquired_positions == -1    
    image_result = sparse.image_inpainting(sparse.last_CBED_diff_map, absent_positions)
        
    print('inpaint time:', time.time() - st, 'seconds')

    # show results
    if sparse.plot:
        st = time.time()
        sparse.plot_step_results(image_result,absent_positions)
        print('figure time:', time.time() - st, 'seconds')
    
    # record progress
    sparse.inpaint_CBED_diff_history.append(np.copy(image_result))
    
    # plt.imshow(sparse.inpaint_CBED_diff_history[-3])
    # plt.show()
        
    # remove least interesting positions
    labels, forbidden_ind = sparse.cluster_uncertainty(image_result, method = 'agglomerative', components=4)
    sparse.allowed_positions[forbidden_ind] = 0 
    
    # forbidden indices are frozen in quant over future rounds but allowed will be updated if existing
    
    # plt.imshow(sparse.allowed_positions)
    # plt.show()
    
    # move to next step level
    sparse.current_step = int(sparse.current_step/2)

# save after final round
sparse.acquired_positions_history.append(np.copy(sparse.acquired_positions))
sparse.allowed_positions_history.append(np.copy(sparse.allowed_positions))
sparse.CBED_diff_history.append(np.copy(sparse.last_CBED_diff_map))

print('done')
#%% Show example CBED
fig = plt.figure()
plt.figure(figsize=(8, 5))
plt.subplot(1, 2, 1)
plt.imshow(np.log10(sparse.exp_dataset[(64,64)]['data']))
plt.subplot(1, 2, 2)
plt.imshow(np.log10(sparse.convenient_dataset[(64,64)]['data']))
#%% Acquire full dataset of region
sparse.take_full_dataset(128)
# filename= 'test_sparse_20250510_WO3_full and sparse part4.pkl'
# with open(filename, 'wb') as file:
#     pickle.dump(full_data, file)


#%% save data as pkl
savename = 'test_sparse_220250510_WO3_streamingexample_full.pkl'
sparse.save_to_file(savename)


# %%
