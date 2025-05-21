# -*- coding: utf-8 -*-
"""
Created on Thu Sep 26 12:24:12 2024

@author: Jacob Smith
"""
import numpy as np
from scipy.ndimage import gaussian_filter
from skimage.metrics import structural_similarity
import hyperspy.api as hs
import skimage as ski
import matplotlib.pyplot as plt
import time

import dask
from multiprocessing.pool import ThreadPool

# Number of CPU threads to work
dask.config.set(pool=ThreadPool(10))
#%% import full data
filepath = "D:\\data\\zhengwu\\nasicon 4dstem example\\"
fname = filepath + "binned_001.npy" # .npy
f4d = np.load(fname)
#%% generic functions
def norm(arr):
    normarr = (arr - np.amin(arr))/(np.amax(arr) - np.amin(arr))
    return normarr;

#%% functions to compare CBED patterns

# compare patterns via normalized difference after gaussian blur
def CBED_diff(cbed1,cbed2,gb = 2):
#    diff = norm(gaussian_filter(cbed1,gb)) - norm(gaussian_filter(cbed2,gb))
    diff = norm(cbed1) - norm(cbed2)
    err = np.mean(np.abs(diff))
    return err;

# SSIM
def SSIM_diff(cbed1,cbed2):
    ssim = structural_similarity(norm(cbed1), norm(cbed2))
    return ssim;

#%% clustering methods
    

#%% wavelet hard thresholding reconstruction - image infilling
    
#%% box search

def get_kernal_indices(i,j,r,i_max,j_max):
    # check for boundary conditions
    if i-r < 0:
        x = np.arange(0,i+r+1)
    elif i+r >= i_max:
        x = np.arange(i-r,i_max)
    else:
        x = np.linspace(i-r,i+r,2*r+1)
    if j-r < 0:
        y = np.arange(0,j+r+1)
    elif j+r >= j_max:
        y = np.arange(j-r,j_max)
    else:
        y = np.linspace(j-r,j+r,2*r+1)            
    
    # find all indices within r
    xx,yy = np.meshgrid(x,y)
    rr = np.sqrt((xx-i)**2+(yy-j)**2).T # fixes errors
    rr_ind = np.argwhere((rr<=r) & (rr!=0))
    rr_ind[:,0] = rr_ind[:,0] + i - r
    rr_ind[:,1] = rr_ind[:,1] + j - r
    
    # fix negative indice boundary condition
    if np.any(rr_ind[:,0] < 0):
        rr_ind[:,0] -= np.amin(rr_ind[:,0])
    if np.any(rr_ind[:,1] < 0):
        rr_ind[:,1] -= np.amin(rr_ind[:,1])
    
    # add weights in future
    
    return rr_ind;

#%% parallel code
def par_code_both(i,j,r,x_max,y_max):
    ind_list = get_kernal_indices(i,j,r,x_max,y_max)
      
    # not all positions are necessarily filled
    check_positions = acquired_positions[ind_list[:,0],ind_list[:,1]]        
    ind_list = check_positions * ind_list.T
    ind_list_ind = np.where(ind_list[0,:]>-1)
    stat_ind_list = ind_list[:,ind_list_ind].squeeze().astype(int)
    
    ind_len = len(stat_ind_list[0,:])
    CBED_diff_list = np.zeros(ind_len)
    SSIM_diff_list = np.zeros(ind_len)
    
    for k in range(0,ind_len):
        CBED_diff_list[k] = CBED_diff(subdata[i,j,:,:],
                      subdata[stat_ind_list[0,k],stat_ind_list[1,k],:,:], gb = 2)
        SSIM_diff_list[k] = SSIM_diff(subdata[i,j,:,:],
                      subdata[stat_ind_list[0,k],stat_ind_list[1,k],:,:])
    
    return np.mean(CBED_diff_list), np.mean(SSIM_diff_list);
#%% parallel code
def par_code_diff(data,i,j,r,x_max,y_max):
    ind_list = get_kernal_indices(i,j,r,x_max,y_max)
      
    # not all positions are necessarily filled
    check_positions = acquired_positions[ind_list[:,0],ind_list[:,1]]        
    ind_list = check_positions * ind_list.T
    ind_list_ind = np.where(ind_list[0,:]>-1)
    stat_ind_list = ind_list[:,ind_list_ind].squeeze().astype(int)
    
    ind_len = len(stat_ind_list[0,:])
    CBED_diff_list = np.zeros(ind_len)
    
    for k in range(0,ind_len):
        CBED_diff_list[k] = CBED_diff(data[i,j,:,:],
                      data[stat_ind_list[0,k],stat_ind_list[1,k],:,:], gb = 2)
    
    return np.mean(CBED_diff_list);
#%% main script with just CBED diff test
r = 4
x_max,y_max,ky,kx = f4d.shape
acquired_positions = np.ones((x_max,y_max))
CBED_diff_map = np.copy(acquired_positions)

st = time.time()

dask_list = []
for i in range(0,x_max):
    for j in range(0,y_max):
#        ind_list = get_kernal_indices(i,j,r,x_max,y_max)
#        
#        # not all positions are necessarily filled
#        check_positions = acquired_positions[ind_list[:,0],ind_list[:,1]]        
#        ind_list = check_positions * ind_list.T
#        ind_list_ind = np.where(ind_list[0,:]>-1)
#        stat_ind_list = ind_list[:,ind_list_ind].squeeze().astype(int)
#        
#        ind_len = len(stat_ind_list[0,:])
#        CBED_diff_list = np.zeros(ind_len)
#        SSIM_diff_list = np.zeros(ind_len)
#        
#        for k in range(0,ind_len):
#            CBED_diff_list[k] = CBED_diff(subdata[i,j,:,:],
#                          subdata[stat_ind_list[0,k],stat_ind_list[1,k],:,:], gb = 2)
#            SSIM_diff_list[k] = SSIM_diff(subdata[i,j,:,:],
#                          subdata[stat_ind_list[0,k],stat_ind_list[1,k],:,:])
#        CBED_diff_map[i,j] = np.mean(CBED_diff_list)
#        SSIM_diff_map[i,j] = np.mean(SSIM_diff_list)
        
        # Dask is generating a list of tasks to perform
        task = dask.delayed(par_code_diff)(f4d,i,j,r,x_max,y_max)
        # Append the tasks to the to-do list
        dask_list.append(task)
        
# Tell dask to run the planned tasks
results = dask.compute(*dask_list)
print('parallel time:', time.time() - st, 'seconds')      

results = np.array(results)
CBED_diff_map = results.reshape(512,512)   

# plot results
fig = plt.figure(figsize=(8, 8),dpi = 100)
ax = fig.add_subplot()
ax.imshow(CBED_diff_map, cmap='viridis')
plt.show()

ski.io.imsave(filepath + "_CBED_difference.tif", CBED_diff_map)
#%% main script with both similarity tests
#r = 4
#subdata = f4d.data[0:128,0:128,:,:]
#x_max,y_max,ky,kx = subdata.shape
#acquired_positions = np.ones((x_max,y_max))
#CBED_diff_map = np.copy(acquired_positions)
#SSIM_diff_map = np.copy(acquired_positions)
#
#st = time.time()
#
#dask_list = []
#for i in range(0,x_max):
#    for j in range(0,y_max):
##        ind_list = get_kernal_indices(i,j,r,x_max,y_max)
##        
##        # not all positions are necessarily filled
##        check_positions = acquired_positions[ind_list[:,0],ind_list[:,1]]        
##        ind_list = check_positions * ind_list.T
##        ind_list_ind = np.where(ind_list[0,:]>-1)
##        stat_ind_list = ind_list[:,ind_list_ind].squeeze().astype(int)
##        
##        ind_len = len(stat_ind_list[0,:])
##        CBED_diff_list = np.zeros(ind_len)
##        SSIM_diff_list = np.zeros(ind_len)
##        
##        for k in range(0,ind_len):
##            CBED_diff_list[k] = CBED_diff(subdata[i,j,:,:],
##                          subdata[stat_ind_list[0,k],stat_ind_list[1,k],:,:], gb = 2)
##            SSIM_diff_list[k] = SSIM_diff(subdata[i,j,:,:],
##                          subdata[stat_ind_list[0,k],stat_ind_list[1,k],:,:])
##        CBED_diff_map[i,j] = np.mean(CBED_diff_list)
##        SSIM_diff_map[i,j] = np.mean(SSIM_diff_list)
#        
#        # Dask is generating a list of tasks to perform
#        task = dask.delayed(par_code)(i,j,r,x_max,y_max)
#        # Append the tasks to the to-do list
#        dask_list.append(task)
#        
## Tell dask to run the planned tasks
#results = dask.compute(*dask_list)
#print('parallel time:', time.time() - st, 'seconds')      
#
#results = np.array(results)
#CBED_diff_map = results[:,0].reshape(128,128)
#SSIM_diff_map = results[:,1].reshape(128,128)       
#
## plot results
#fig, axs = plt.subplots(2, figsize=(8, 4))
#axs[0].imshow(CBED_diff_map, cmap='viridis')
#axs[1].imshow(SSIM_diff_map, cmap='viridis_r')
#plt.show()

#ski.io.imsave(path+name+"_segmented.tif", label_np)

#%% time test
#
#st = time.time()
#for r in range(0,100):
#    CBED_diff_list[k] = CBED_diff(subdata[i,j,:,:],
#              subdata[stat_ind_list[0,k],stat_ind_list[1,k],:,:], gb = 2)
#print('CBED diff time:', time.time() - st, 'seconds')
#st = time.time()
#for r in range(0,100):
#    SSIM_diff_list[k] = SSIM_diff(subdata[i,j,:,:],
#              subdata[stat_ind_list[0,k],stat_ind_list[1,k],:,:])
#print('SSIM time:', time.time() - st, 'seconds')