from sparse_acquisition_dev_script_060225 import dynamic_acquisition

import numpy as np
from sklearn.gaussian_process import GaussianProcessRegressor
from sklearn.gaussian_process.kernels import RBF, ConstantKernel as C

def norm(self,arr):
    normarr = (arr - np.amin(arr))/(np.amax(arr) - np.amin(arr))
    return normarr

# compare patterns via normalized difference 
def CBED_diff(self,cbed1,cbed2):
    diff = self.norm(cbed1) - self.norm(cbed2)
    err = np.mean(np.abs(diff))
    return err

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
#%%
import numpy as np
import matplotlib.pyplot as plt
from scipy.optimize import curve_fit, leastsq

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
        
        popt, pcov = curve_fit(power_law, x, y)
        a, b = popt

        slice_background = power_law(slice_inds, a, b)
        slice_adj = slice - slice_background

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

# test code
import time
st = time.time()
        
slice = [32,23,35,46,34,67,78,180,98,57,37,24,34,30,20]
param_1d_gaussian = [50, 4, 1, 3, 'linear'] # amplitude, center, sigma, background_length, model
val = eels_gaussian_fit(slice,param_1d_gaussian)


print('time to quant:', (time.time() - st)*1000, 'milliseconds')