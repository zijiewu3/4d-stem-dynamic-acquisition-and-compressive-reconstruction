import json

nb_path = r'c:\Users\2g5\4d-stem-dynamic-acquisition-and-compressive-reconstruction-1\Offline_reader.ipynb'

with open(nb_path, 'r', encoding='utf-8') as f:
    nb = json.load(f)

new_source = """\
import ipywidgets as widgets
from IPython.display import display
import matplotlib.pyplot as plt
import numpy as np

for cbed in cbed_data:
    cbed_idx = int(cbed['name'].split('_')[0])

    before = [h for h in haadf_data if int(h['name'].split('_')[0]) < cbed_idx]
    after  = [h for h in haadf_data if int(h['name'].split('_')[0]) > cbed_idx]
    hb = max(before, key=lambda h: int(h['name'].split('_')[0])) if before else None
    ha = min(after,  key=lambda h: int(h['name'].split('_')[0])) if after  else None

    frames = cbed['data']          # (N, H, W) uint32 - keep original to save memory
    n_frames = frames.shape[0]

    sample = frames[::max(1, n_frames // 10)].ravel()
    p1   = float(np.percentile(sample, 1))
    p99  = float(np.percentile(sample, 99))
    dmax = float(frames.max())

    frame_slider = widgets.IntSlider(
        value=0, min=0, max=n_frames - 1, step=1,
        description='Frame', continuous_update=False,
        layout=widgets.Layout(width='80%'))
    vmin_slider = widgets.FloatSlider(
        value=p1, min=0, max=dmax, step=1.0,
        description='vmin', continuous_update=False, readout_format='.0f',
        layout=widgets.Layout(width='80%'))
    vmax_slider = widgets.FloatSlider(
        value=p99, min=0, max=dmax, step=1.0,
        description='vmax', continuous_update=False, readout_format='.0f',
        layout=widgets.Layout(width='80%'))

    def make_updater(frames_ref, haadf_b, haadf_a, cbed_d):
        def update(frame_idx, vmin, vmax):
            fig, axes = plt.subplots(1, 3, figsize=(15, 5))

            if haadf_b is not None:
                axes[0].imshow(haadf_b['data'], cmap='gray')
                axes[0].set_title(
                    f"#{haadf_b['name'].split('_')[0]} HAADF (before)\\n{haadf_b['timestamp']}")
            else:
                axes[0].text(0.5, 0.5, 'No HAADF before', ha='center', va='center',
                             transform=axes[0].transAxes)
            axes[0].axis('off')

            axes[1].imshow(frames_ref[frame_idx], cmap='inferno', vmin=vmin, vmax=vmax)
            axes[1].set_title(
                f"#{cbed_d['name'].split('_')[0]} CBED  frame {frame_idx + 1}/{frames_ref.shape[0]}\\n"
                f"{cbed_d['timestamp']}")
            axes[1].axis('off')

            if haadf_a is not None:
                axes[2].imshow(haadf_a['data'], cmap='gray')
                axes[2].set_title(
                    f"#{haadf_a['name'].split('_')[0]} HAADF (after)\\n{haadf_a['timestamp']}")
            else:
                axes[2].text(0.5, 0.5, 'No HAADF after', ha='center', va='center',
                             transform=axes[2].transAxes)
            axes[2].axis('off')

            plt.tight_layout()
            plt.show()
        return update

    updater = make_updater(frames, hb, ha, cbed)
    out = widgets.interactive_output(updater, {
        'frame_idx': frame_slider,
        'vmin':      vmin_slider,
        'vmax':      vmax_slider,
    })

    display(widgets.VBox([
        widgets.HTML(f"<h3>CBED #{cbed_idx} &mdash; {cbed['timestamp']}</h3>"),
        frame_slider, vmin_slider, vmax_slider,
        out,
        widgets.HTML("<hr/>"),
    ]))
"""

new_cell = {
    "cell_type": "code",
    "execution_count": None,
    "id": "cell-2-widgets",
    "metadata": {},
    "outputs": [],
    "source": new_source
}

# Insert after the first cell (cell-1)
nb['cells'].insert(1, new_cell)

with open(nb_path, 'w', encoding='utf-8') as f:
    json.dump(nb, f, indent=1)

print("Done. Cells now:", [c['id'] for c in nb['cells']])
