import pickle
import numpy as np
from pathlib import Path

folder = Path(r'C:\Users\2g5\OneDrive - Oak Ridge National Laboratory\QCAD LDRD\Clean BiSe Trajectories - for Soumendu\Rapid blanker CBED - 250915\250916')

for f in sorted(folder.glob('*.pkl'), key=lambda p: int(p.stem.split('_')[0])):
    with open(f, 'rb') as fh:
        d = pickle.load(fh)
    print('File:', f.name)
    print('  keys:', list(d.keys()))
    print('  type:', d['type'])
    data = d['data']
    if hasattr(data, 'shape'):
        print('  data shape:', data.shape, 'dtype:', data.dtype)
    elif isinstance(data, list):
        print('  data: list, len =', len(data))
        for ii, item in enumerate(data[:3]):
            if hasattr(item, 'shape'):
                print(f'    [{ii}] shape={item.shape} dtype={item.dtype}')
            elif isinstance(item, list):
                print(f'    [{ii}] list len={len(item)}')
            else:
                print(f'    [{ii}] type={type(item)}')
    else:
        print('  data type:', type(data))
    if 'haadf' in d:
        h = np.array(d['haadf'])
        print('  haadf key shape:', h.shape)
    print()
