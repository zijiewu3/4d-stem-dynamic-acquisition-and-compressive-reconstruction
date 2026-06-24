import h5py
#import pandas as pd
print("i")
with h5py.File('G:\\Zijie Wu\\series_69_master.h5', 'r') as hdf:
    print(hdf.keys())
    print("a")
    print(hdf['entry']['data']['data_900000'])