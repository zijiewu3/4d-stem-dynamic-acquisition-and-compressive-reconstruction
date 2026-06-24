# -*- coding: utf-8 -*-
"""
Created on Thu Mar  6 12:41:14 2025

@author: Jacob Smith
"""
import numpy as np
#import hyperspy.api as hs
from skimage.restoration import inpaint
import dask
from multiprocessing.pool import ThreadPool
# import skimage as ski
from sklearn import mixture
import matplotlib.pyplot as plt
# Number of CPU threads to work
dask.config.set(pool=ThreadPool(10))
import pickle
from acquisition_wrapper import acquisition



class dynamic_acquisition:
    
    def __init__(self):
        
        self.experiment_type = []
        self.exp_dataset = {}
        self.meta_data = {}
        self.max_data_shape = []
        
        

        self.acquired_positions = [] # -1 is no data at position, matrix multiplication flags unacquired positions as negative
        self.allowed_positions = [] # same size as acquired positions

        self.acquired_positions_history = []
        self.allowed_positions_history = []
        self.CBED_diff_history = []
        self.inpaint_CBED_diff_history = []
        self.get_pos_history = []
        self.banned_pos_history = []
        
        
        'adjustable acquisition parameters'
        self.initial_step = 16 # must be power of 2
        self.adjust_clustering_results = 1 # default is 1, change to adjust binning sensitivity
        self.FOV = [] # field of view size in pixels
        self.plot = False # display data as acquired - slows everything down
        '''
        establish acquisition variables (initial sampling rate vs. maximum sampling rate)
        '''
    
    def begin_experiment(self):
        self.acquired_positions = -1*np.ones(self.FOV) # -1 is no data at position, matrix multiplication flags unacquired positions as negative
        self.allowed_positions = np.ones(self.FOV) # same size
        self.current_step = self.initial_step
        self.last_CBED_diff_map = np.zeros(self.FOV) #designed to update with each round

    def synth_experiment(self, path):
        # working as intended
        
        self.full_dataset = hs.load(path, lazy = True)
        self.experiment_type = "synth"
        
        self.exp_dataset = self.convert_array_to_dictionary(self.full_dataset.data.compute())
        self.max_data_shape = self.full_dataset.data.shape
        self.FOV = self.max_data_shape[0:2]
        
    def convert_array_to_dictionary(self, data, dimoffset = [0,0]):
        # working as intended
        'dict def: keys {x int _ y int}{"data": array at x,y, "x": x int, "y": y int}'
        
        data_dict = {}
        dims = np.array(data).shape # assume numpy array
        
        for i in range(dimoffset[0], dimoffset[0] + dims[0]):
            for j in range(dimoffset[1], dimoffset[1] + dims[1]):
                key_str = f'{str(i)}_{str(j)}'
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
    
    def make_rect_position_list(self, dimlength, dimoffset = [0,0]):
        # working as intended
        # generates complete position list to prepare dictionary compatible format        
        # dimlength = [4,4]
        # dimoffset = [0,0]        
        
        position_list = []
        for i in range(dimoffset[0],dimlength[0]+dimoffset[0]):
            for j in range(dimoffset[1],dimlength[1]+dimoffset[1]):
                key_str = f'{str(i)}_{str(j)}'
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

    def acquire_data(self, position_list):
        '''
        Parameters
        ----------
        position_list : list
            dictionary List of positions containing two integers corresponding to scan locations to retrieve data from.
        '''
        data_dict = {}
        
        if self.experiment_type == 'synth':
            for i in position_list:
                data_dict[i] = self.exp_dataset[i]
                x, y = data_dict[i]['x'], data_dict[i]['y']
                self.acquired_positions[x,y] = 1

        elif self.experiment_type == 'experiments':
            numerical_position_list = []
            for pos in position_list:
                numerical_position_list.append([int(x)/self.FOV[0]*5-2.5 for x in pos.split('_')])
            #numerical_position_list = [[self.exp_dataset[pos]['x']/self.FOV[0]*5-2.5, self.exp_dataset[pos]['y']/self.FOV[1]*5-2.5] for pos in position_list]
            datasets, AO0s, AO1s = acquisition(numerical_position_list, exposure_time = 5e-5)
            ii = 0
            if len(position_list) != np.sum([len(ds) for ds in datasets]):
                KeyError('number of CBED patterns does not match')
            for dataset in datasets:
                for data in dataset:
                   
                    self.exp_dataset[position_list[ii]] = {}
                    self.exp_dataset[position_list[ii]]['data'] = data
                    self.exp_dataset[position_list[ii]]['x'] = int(position_list[ii].split('_')[0])
                    self.exp_dataset[position_list[ii]]['y'] = int(position_list[ii].split('_')[1])
                    #x, y = self.exp_dataset[position_list[ii]]['x'], self.exp_dataset[position_list[ii]]['y']
                    self.acquired_positions[self.exp_dataset[position_list[ii]]['x'],self.exp_dataset[position_list[ii]]['y']] = 1
                    ii += 1


            

            
        # else:
        #     data_dict = FPGAFUNCTION()
        
        self.get_pos_history.append(position_list)
        
        return data_dict
    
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
                    key_str = f'{str(x)}_{str(y)}'    
                    pos_list.append(key_str)
            
        return pos_list
 
    def quant_acquired_data(self, r, dimoffset = [0,0], set_FOV = [], method = 'mean_abs_diff'):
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
            _, ind_len = ind_list.shape
            CBED_diff_list = np.zeros(ind_len)
            # only grab first CBED pattern once
            CBED_1 = self.exp_dataset[f'{str(i)}_{str(j)}']['data']
            
            for k in range(0,ind_len):
                CBED_diff_list[k] = self.CBED_diff(CBED_1,
                              self.exp_dataset[f'{str(ind_list[0,k])}_{str(ind_list[1,k])}']['data'])
            CBED_diff_list = np.mean(CBED_diff_list)
        else:
            CBED_diff_list = 0 # do not update, orphaned position
        
        return CBED_diff_list;
    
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
    
    def plot_step_results(self,image_result,absent_positions):
        fig, axs = plt.subplots(1,3, figsize=(12, 4))
        axs[0].hist(image_result, bins = 100)
        axs[1].imshow(absent_positions, cmap = 'PuRd')
        axs[2].imshow(image_result, cmap = 'viridis')
        plt.show()
        
    def cluster_uncertainty(self,image_result):
        # cluster uncertainty map
        diff_bins = np.histogram(image_result, bins = 100)
        diff_gmm = np.array([diff_bins[1][0:100]+(diff_bins[1][-1] - diff_bins[1][-2])/2,diff_bins[0]]).T
        gmm = mixture.BayesianGaussianMixture(
        n_components=4,
        covariance_type="full",
            ).fit(diff_gmm)
        cluster_bins = gmm.predict(diff_gmm)
        
        if self.plot:
            # show bins
            num_bins = np.amax(cluster_bins) + 1
            cmap = plt.get_cmap('jet')
            bin_colors = np.linspace(0,1,num_bins)
            rgba = cmap(bin_colors)
        
            fig, ax = plt.subplots()
            for i in range(0,num_bins):
                get_ind = np.where(cluster_bins == i)
                if len(get_ind[0]) != 0: # sometimes clustering returns nonsense indices
                    bar_x = diff_gmm[get_ind,0].squeeze()
                    bar_y = diff_gmm[get_ind,1].squeeze()
                    bar_width = 0.5*(bar_x[1] - bar_x[0])
                    ax.bar(bar_x, bar_y, width = bar_width, color = rgba[i])
            plt.show()
            
        return cluster_bins, diff_gmm
    
    def save_to_file(self, filename):
        with open(filename, 'wb') as file:
            pickle.dump(self, file)
            
    def load_from_file(filename):
        with open(filename, 'rb') as file:
            return pickle.load(file)
        
        
           
#%%    Get test data working
import time
st = time.time()
#filepath = "D:\\code\\compressive sensing\\acquisition\\data\\"
#fname = filepath + "nasicon_crop.hspy" # .npy
sparse = dynamic_acquisition()
#sparse.synth_experiment(fname)
#print('load time:', time.time() - st, 'seconds')

# f4d_crop = sparse.full_dataset.inav[0:64,0:64]
# f4d_crop.save("D:\\code\\compressive sensing\\acquisition\\data\\nasicon_crop_crop.hspy")

#%% set up calculations
sparse.initial_step = 8 # must be power of 2
sparse.adjust_clustering_results = 1
sparse.plot = True
sparse.FOV = [128, 128]
sparse.experiment_type = 'experiments'
#sparse.max_data_shape = [128,128]
#%% run experiment
sparse.begin_experiment()

#%% data retrieval example
# st = time.time()
# test_shape = [4,4,132,132]
# test_offset = [4,4]
# test_pos = sparse.make_rect_position_list(test_shape[0:2],test_offset) # makes rectangular list, positions can be arbitrary list though
# test_get_pos = sparse.acquire_data(test_pos) # arbitrary list shape accepted - can be random set of acceptable coordinates
# test_pos_data = sparse.convert_dictionary_to_array(test_get_pos, test_shape, test_offset) # returns rectangular N-d array - assumes user knows shape and offset
# test_retrieve_data = sparse.get_data(test_pos)
# print('test time:', (time.time() - st)*1000, 'milliseconds')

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
    pos_data = sparse.acquire_data(pos_list) # get data for present step size
    
    print('test time:', (time.time() - st)*1000, 'milliseconds')
    
    # CBED mean(diff) map - updates sparse.last_CBED_diff_map - helps for multiple iterations
    sparse.quant_acquired_data(sparse.current_step, method = 'mean_abs_diff')
    
    print('test time:', (time.time() - st)*1000, 'milliseconds')
    
    # show before infilling    
    if sparse.plot:
        plt.imshow(sparse.last_CBED_diff_map)
        plt.show()
    
        print('test time:', (time.time() - st)*1000, 'milliseconds')
    
    st = time.time()
    
    # inpaint unacquired positions
    absent_positions = sparse.acquired_positions == -1    
    image_result = inpaint.inpaint_biharmonic(sparse.last_CBED_diff_map, absent_positions)
        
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
    cluster_data = image_result[np.where(sparse.allowed_positions == 1)]
    
    cluster_bins, diff_gmm = sparse.cluster_uncertainty(cluster_data)
    
    # sanity check to prevent weird clustering where highest and lowest bins are clustered together
    least_bin_ind = cluster_bins[0]
    next_ind = np.where(cluster_bins != least_bin_ind)
    trim_below = sparse.adjust_clustering_results * (diff_gmm[next_ind[0][0]-1, 0] + (diff_gmm[-1,0] - diff_gmm[-2,0])/2)
    
    # create forbidden locations
    forbidden_ind = np.where(image_result < trim_below)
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

#%% save data
savename = 'test_sparse_20250410.pkl'
sparse.save_to_file(savename)