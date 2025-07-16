import numpy as np

def convert_array_to_dictionary(data, dimoffset = [0,0]):
    # working as intended
    'dict def: keys {(x int, y int)}{"data": array at x,y, "x": x int, "y": y int}'
    
    data_dict = {}
    dims = np.array(data).shape # assume numpy array
    
    for i in range(dimoffset[0], dimoffset[0] + dims[0]):
        for j in range(dimoffset[1], dimoffset[1] + dims[1]):
            key_str = (i,j)
            data_dict[key_str] = {"data": data[i - dimoffset[0],j - dimoffset[1],...],"x": i, "y": j}
            
    return data_dict

def convert_dictionary_to_array(data_dict, data_shape, dimoffset = [0,0]):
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

def make_rect_position_list(dimlength, dimoffset = [0,0]):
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