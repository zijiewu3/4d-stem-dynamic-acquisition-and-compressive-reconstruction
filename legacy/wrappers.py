import requests
import json
import re
import os
from urllib.parse import urljoin
from collections import defaultdict
import h5py
import numpy as np
import hdf5plugin



class HTTPParameterClient:
    
    def __init__(self, timeout=10):
        self.session = requests.Session()
        self.timeout = timeout  # optional timeout for requests
        self.dict_data ={'value':8040.0}
        self.data_json = json.dumps(self.dict_data)
        self.BASE_URL = "http://10.42.41.10"  # Replace with actual endpoint
        self.MID_URL = "api/1.8.0/config"

    def get_param(self, device, parameter, **kwargs):
        """GET a specific parameter value."""
        url = f"{self.BASE_URL}/{device}/{self.MID_URL}/{parameter}"
        try:
            response = self.session.get(url, data = self.data_json, **kwargs)
            response.raise_for_status()
            return response.json()
        except requests.RequestException as e:
            print(f"GET request failed: {e}")
            return None

    def set_param(self, device, parameter, value, **kwargs):
        """POST a parameter value to the server."""
        url = f"{self.BASE_URL}/{device}/{self.MID_URL}/{parameter}"
        payload =  {'value': value}
        try:
            response = self.session.put(url, json=payload, **kwargs)
            response.raise_for_status()
            return response.json()
        except requests.RequestException as e:
            print(f"POST request failed: {e}")
            print(url, payload)
            return None
        
    def toggle_detector_arm(self, parameter, value, **kwargs):
        url = f"{self.BASE_URL}/detector/api/1.8.0/command/{parameter}"
        payload = {'value': value}
        try:
            response = requests.put(url, json=payload, **kwargs)
            response.raise_for_status()
            return response.json()
        except requests.RequestException as e:
            print(f"POST request failed: {e}")
            print(url, payload)
            return None
        
    def arm_detector(self):

        try:
            response = requests.put('http://10.42.41.10/detector/api/1.8.0/command/arm', json={})
            response.raise_for_status()
            return response.json()
        except requests.RequestException as e:
            print(f"POST request failed: {e}")
            #print(url, payload)
            return None

    def disarm_detector(self):
        arm = requests.put('http://10.42.41.10/detector/api/1.8.0/command/disarm', json={})


        

def download_latest_series(base_url, output_dir="downloads"):
    # Step 1: Get directory listing
    print(f"Fetching file list from: {base_url}")
    response = requests.get(base_url)
    response.raise_for_status()

    # Step 2: Find all matching .h5 filenames
    file_pattern = re.compile(r'series_(\d+)_data_(\d+)\.h5')
    matches = file_pattern.findall(response.text)

    if not matches:
        print("No matching files found.")
        return None, 0

    # Step 3: Group files by series_id
    files_by_series = defaultdict(list)
    for series_id, file_index in matches:
        files_by_series[series_id].append(int(file_index))
    print('all files: ', files_by_series)

    # Step 4: Choose the series with the largest series_id
    latest_series = max(files_by_series, key=int)
    file_indices = list(set(sorted(files_by_series[latest_series])))
    max_index = max(file_indices)
    num_files = len(file_indices)

    print(f"Latest series detected: {latest_series} ({num_files} files)")

    # Step 5: Download files
    os.makedirs(output_dir, exist_ok=True)
    for index in file_indices:
        filename = f"series_{latest_series}_data_{index:06d}.h5"
        file_url = urljoin(base_url + "/", filename)
        local_path = os.path.join(output_dir, filename)

        print(f"Downloading: {filename}")
        with requests.get(file_url, stream=True) as r:
            r.raise_for_status()
            with open(local_path, 'wb') as f:
                for chunk in r.iter_content(chunk_size=8192):
                    f.write(chunk)

    print(f"Downloaded {num_files} files from series {latest_series} to '{output_dir}'")

    # ✅ Return the latest series ID and number of files
    return latest_series, num_files

def get_data(fn):
  with h5py.File(fn, "r") as hdf:
    dataset_path = "/entry/data/data"
    if dataset_path in hdf:
        dataset = hdf[dataset_path]
        print(f"Dataset shape: {dataset.shape}, Data type: {dataset.dtype}")
        data = dataset[...]
        return data, dataset.shape
    
def get_data_direct(fn, buffer):
    """Loads dataset from an HDF5 file in chunks into a preallocated buffer."""
    with h5py.File(fn, "r") as hdf:
        dataset_path = "/entry/data/data"
        if dataset_path in hdf:
            dataset = hdf[dataset_path]
            dataset.read_direct(buffer)  # Reads data directly into preallocated memory
        else:
            raise KeyError(f"Dataset not found in {fn}")


def load_data(output_dir, latest_series, num_files):
    
    path = f'{output_dir}/'
    datasets = []
    data_shape = None

    for i in range(1,num_files+1):
        fn = f"series_{latest_series}_data_{i:06d}.h5"

        if i != num_files and i != 1:
            data = np.empty(data_shape, dtype=np.uint8)
            get_data_direct(fn, data)


        else: # last dataset, we don't know how large it is (although you can technically do the math and find out)
            data, data_shape = get_data(fn)
            

        datasets.append(data)

        del data
    return datasets
