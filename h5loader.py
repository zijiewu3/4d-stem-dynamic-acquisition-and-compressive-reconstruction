# -*- coding: utf-8 -*-
from dynamic_sampling import dynamic_acquisition
from pathlib import Path
import pickle
import h5py

class H5Loader:
    VALID_SUFFIXES = ("nonsparse", "sparse", "sparse_convenient")

    def __init__(self, root_path, lazy=False):
        self.root = Path(root_path).expanduser().resolve()
        self.lazy = lazy
        self.flags = {}
        self.data = {}
        self._load_pickle()
        self._load_all_h5()

    @classmethod
    def from_lazy(cls, root_path):
        """Shortcut to create a loader in lazy mode."""
        return cls(root_path, lazy=True)

    def _load_pickle(self):
        pkl = self.root.with_suffix(".pkl")
        if pkl.exists():
            self.flags["Class"] = True
            with open(pkl, "rb") as f:
                self.class_obj = pickle.load(f)
        else:
            self.flags["Class"] = False
            self.class_obj = None

    def _load_all_h5(self):
        for suf in self.VALID_SUFFIXES:
            h5file = self.root.with_name(f"{self.root.stem}_{suf}.h5")
            if h5file.exists():
                self.flags[suf] = True
                if self.lazy:
                    # store handle for later slicing
                    self.data[suf] = h5py.File(h5file, "r")
                else:
                    if suf != 'nonsparse':
                        with h5py.File(h5file, "r") as f:
                            self.data[suf] = self._eager_load(f)
                    else:
                        # groups are named in "f0", "f1", ..., "fN" format
                        with h5py.File(h5file, "r") as f:
                            self.data[suf] = [f[grp]["data"][:] for grp in f]
            else:
                self.flags[suf] = False

    def _eager_load(self, h5f):
        out = {}
        for grp in h5f:
            x, y = map(int, grp.split("_"))
            ds = h5f[grp]
            out[(x, y)] = {
                "data": ds["data"][()],
                "x": ds["x"][()],
                "y": ds["y"][()],
            }
        return out

    @classmethod
    def load_range(cls, root_path, suffix, keys):
        """
        Load only a subset of entries from the given <root>_<suffix>.h5 file.
        
        Parameters
        ----------
        root_path : str or Path
            Path to the file root (without suffix or extension).
        suffix : str
            One of "nonsparse", "sparse", or "sparse_convenient".
        keys : iterable of tuple(int,int) or str
            If tuple, interpreted as (x,y) → group "x_y"; if str, used directly.
        
        Returns
        -------
        dict
            Mapping each key → {"data": np.ndarray, "x": np.ndarray, "y": np.ndarray}.
        """
        root = Path(root_path).expanduser().resolve()
        if suffix not in cls.VALID_SUFFIXES:
            raise ValueError(f"Unknown suffix '{suffix}'. Valid: {cls.VALID_SUFFIXES}")
        h5file = root.with_name(f"{root.stem}_{suffix}.h5")
        if not h5file.exists():
            raise FileNotFoundError(f"No HDF5 file found at {h5file}")

        result = {}
        with h5py.File(h5file, "r") as f:
            for key in keys:
                grp_name = f"{key[0]}_{key[1]}" if isinstance(key, tuple) else key
                if grp_name in f:
                    grp = f[grp_name]
                    result[key] = {
                        "data": grp["data"][()],
                        "x": grp["x"][()],
                        "y": grp["y"][()],
                    }
                else:
                    print(f"Warning: group '{grp_name}' not found in {h5file.name}; skipping.")
        return result

# #%%
# filepath = 'nasicon_crop_crop_test'
# # standard eager loader
# loader = H5Loader(filepath)

# # lazy-loading loader
# lazy_loader = H5Loader.from_lazy(filepath)

# # pull in only a few entries from the “sparse” file:
# subset = H5Loader.load_range(filepath, "sparse", [(0,0), (5,2), (10,10)])
# # subset[(0,0)] is {"data": ..., "x": ..., "y": ...} etc.
