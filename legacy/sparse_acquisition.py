# -*- coding: utf-8 -*-
"""
Created on Wed Oct  9 11:23:26 2024

@author: Jacob Smith
"""

""" 
BIG QUESTIONS:
    HOW TO DECIDE WHICH AND HOW MANY PIXELS TO TAKE NEXT
        select positions randomly past threshold (avoid geographic bias)
        regular pattern infill past threshold (most predictable)
        triangle search infill past threshold (predictable but computationally intense)
        normalized top % difference batches (target least known, prone to getting stuck)
    WHEN TO DECLARE A PIXEL/REGION SUFFICIENTLY SAMPLED
        normalized % difference threshold
        range variation ( absolute difference of kernals radius)

set min-max sampling
set minimum norm or abs diff to justify further sampling

develop noise difference estimator

e.g. 64x64 start
for now, assume full empty np.zeros array to add data to, in reality, more likely to be 3D linear data + list of CBED positions




create large while loop with termination conditions
"""
#%% import libraries
import numpy as np
import hyperspy.api as hs
# import skimage as ski
from sklearn import mixture
import matplotlib.pyplot as plt
import time
from skimage.restoration import inpaint
import dask
from multiprocessing.pool import ThreadPool

# Number of CPU threads to work
dask.config.set(pool=ThreadPool(10))
#%% functions
def norm(arr):
    normarr = (arr - np.amin(arr))/(np.amax(arr) - np.amin(arr))
    return normarr;

# compare patterns via normalized difference 
def CBED_diff(cbed1,cbed2):
    diff = norm(cbed1) - norm(cbed2)
    err = np.mean(np.abs(diff))
    return err;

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

def par_code_diff(data,acquired_positions,i,j,r,x_max,y_max):
    ind_list = get_kernal_indices(i,j,r,x_max,y_max)
      
    # not all positions are necessarily filled
    check_positions = acquired_positions[ind_list[:,0],ind_list[:,1]]        
    ind_list = check_positions * ind_list.T
    
    # remove unacquired x coordinates
    if len(ind_list) > 2: # check for orphaned positions
        ind_list_ind = np.where(ind_list[0,:]>-1)
        ind_list = ind_list[:,ind_list_ind].squeeze().astype(int)
    elif (len(ind_list) == 2 and np.all(ind_list>-1)): # check for single valid indice
        ind_list = ind_list
    
    if len(ind_list) > 2: # check for orphaned positions
        # remove unacquired y coordinates
        ind_list_ind = np.where(ind_list[1,:]>-1)
        ind_list = ind_list[:,ind_list_ind].squeeze().astype(int)
    elif (len(ind_list) == 2 and np.all(ind_list>-1)): # check for single valid indice
        ind_list = ind_list
        
    if len(ind_list)>2: # check for orphaned positions
        _, ind_len = ind_list.shape
        CBED_diff_list = np.zeros(ind_len)
        for k in range(0,ind_len):
            CBED_diff_list[k] = CBED_diff(data[i,j,:,:],
                          data[ind_list[0,k],ind_list[1,k],:,:])
    elif len(ind_list) == 2:
        CBED_diff_list = CBED_diff(data[i,j,:,:],
                      data[ind_list[0].astype(int),ind_list[1].astype(int),:,:])
    else:
        CBED_diff_list = 0
    
    return np.mean(CBED_diff_list);

def add_new_position(x,y,acquired_positions):
    # assume CBED patterns are updated one-by-one via dictionary method as they're acquired from microscope
    # indices are [x,y] array
    # revise as class function in the future
    acquired_positions[x,y] = 1
    return acquired_positions;

def get_uncertainty_map(data,acquired_positions,allowed_positions,r,FOVx,FOVy):
    # take measurements only at acquired positions that are not also forbidden positions
    
    update_inds = np.where((acquired_positions*allowed_positions) ==1)
    
    st = time.time()

    dask_list = []
    for i in range(0,len(update_inds[0])):
        # Dask is generating a list of tasks to perform
        # print(i)
        task = dask.delayed(par_code_diff)(f4d,acquired_positions,update_inds[0][i],update_inds[1][i],r,FOVx,FOVy)
        # Append the tasks to the to-do list
        dask_list.append(task)
            
    # Tell dask to run the planned tasks
    results = np.array(dask.compute(*dask_list))
    print('parallel time:', time.time() - st, 'seconds')      
    
    # reshape results into useful format
    cbed_difference_map = -1*np.ones(acquired_positions.shape)
    cbed_difference_map[update_inds] = results
    return cbed_difference_map;

def plot_step_results(image_result,absent_positions):
    fig, axs = plt.subplots(1,3, figsize=(12, 4))
    axs[0].hist(image_result, bins = 100)
    axs[1].imshow(absent_positions, cmap = 'PuRd')
    axs[2].imshow(image_result, cmap = 'viridis')
    plt.show()
    
def cluster_uncertainty(image_result, plot = False):
    # cluster uncertainty map
    diff_bins = np.histogram(image_result, bins = 100)
    diff_gmm = np.array([diff_bins[1][0:100]+(diff_bins[1][1] - diff_bins[1][0])/2,diff_bins[0]]).T
    gmm = mixture.BayesianGaussianMixture(n_components=3, init_params='kmeans', tol=1e-6).fit(diff_gmm)
    cluster_bins = gmm.predict(diff_gmm)
    
    if plot:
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
#%% import data
filepath = "D:\\data\\zhengwu\\nasicon 4dstem example\\Workspace 018\\"
fname = filepath + "binned_018.dm4" # .npy
f4d = hs.load(fname).data

#%% set up calculations
plot = False

FOVx,FOVy,ky,kx = f4d.shape # set maximum size of 4dstem dataset
acquired_positions = -1*np.ones((FOVx,FOVy)) # -1 is no data at position, matrix multiplication flags unacquired positions as negative
allowed_positions = np.ones((FOVx,FOVy)) # same size
CBED_diff_map = np.copy(acquired_positions) # same size

minimum_sampling_rate = 16 # Distance between pixals

acquired_positions_history = []
allowed_positions_history = []
CBED_diff_history = []
inpaint_CBED_diff_history = []

#%% test code to setup new data insertion
'NOTE: FOR LOOPS ARE TEMPORARY. EVENTUALLY, FUNCTION IS PART OF A CLASS TO ADD CBED PATTERNS ONE-BY-ONE TO DICTIONARY'
step = 16
for x in range(0,FOVx,step):
    for y in range(0,FOVy,step):
#        print(x)
#        print(y)
        acquired_positions = add_new_position(x,y,acquired_positions)


#%% inpaint uncertainty map
r = step
new_map = get_uncertainty_map(f4d,acquired_positions,allowed_positions,r,FOVx,FOVy)
absent_positions = acquired_positions == -1

#%%
st = time.time()
image_result = inpaint.inpaint_biharmonic(new_map, absent_positions)
print('inpaint time:', time.time() - st, 'seconds')

#%%
st = time.time()
# show results
if plot:
    plot_step_results(image_result,absent_positions)

# record progress
CBED_diff_history.append(new_map)
inpaint_CBED_diff_history.append(new_map)
acquired_positions_history.append(acquired_positions)
allowed_positions_history.append(allowed_positions)
print('figure time:', time.time() - st, 'seconds')

#%% remove least interesting positions
cluster_bins, diff_gmm = cluster_uncertainty(image_result, plot = plot)
least_bin_ind = cluster_bins[0]
trim_below =  np.amax(diff_gmm[np.where(cluster_bins == least_bin_ind),0] + (diff_gmm[1,0] - diff_gmm[0,0])/2)

# create forbidden locations
forbidden_ind = np.where(image_result < trim_below)
allowed_positions[forbidden_ind] = 0

plt.imshow(allowed_positions)
plt.show()
#%% take next round of data

step = 8
for x in range(0,FOVx,step):
    for y in range(0,FOVy,step):
#        print(x)
#        print(y)
        if (allowed_positions[x,y]*acquired_positions[x,y] == -1): # -1 if not acquired and not forbidden, 0 if forbidden, 1 if already acquired but not forbidden
            acquired_positions = add_new_position(x,y,acquired_positions)

#%%
r = step
new_map = get_uncertainty_map(f4d,acquired_positions,allowed_positions,r,FOVx,FOVy)
absent_positions = acquired_positions == -1

#%%
st = time.time()

# fill forbidden positions with prior information
new_map[forbidden_ind] = image_result[forbidden_ind]

image_result = inpaint.inpaint_biharmonic(new_map, absent_positions)
print('inpaint time:', time.time() - st, 'seconds')

#%%
st = time.time()
# show results
if plot:
    plot_step_results(image_result,absent_positions)

# record progress
CBED_diff_history.append(new_map)
inpaint_CBED_diff_history.append(new_map)
acquired_positions_history.append(acquired_positions)
allowed_positions_history.append(allowed_positions)
print('figure time:', time.time() - st, 'seconds')

#%% remove least interesting positions
cluster_bins, diff_gmm = cluster_uncertainty(image_result, plot = plot)
least_bin_ind = cluster_bins[0]
trim_below =  np.amax(diff_gmm[np.where(cluster_bins == least_bin_ind),0] + (diff_gmm[1,0] - diff_gmm[0,0])/2)

# create forbidden locations
forbidden_ind = np.where(image_result < trim_below)
allowed_positions[forbidden_ind] = 0

plt.imshow(allowed_positions)
plt.show()













































