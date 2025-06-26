# %%
from dynamic_sampling import dynamic_acquisition
import tkinter as tk
from tkinter import Label, Button, Canvas, Frame, ttk
import numpy as np
from PIL import Image, ImageTk
import pickle
import matplotlib.pyplot as plt
import scipy.ndimage as ND

class DynamicSamplingReview:
    def __init__(self, root, sparse_object):
        self.root = root
        self.sparse = sparse_object

        # Set the title of the window
        self.root.title("Dynamic Sampling Review")

        # Create a frame for the images
        self.image_frame = tk.Frame(self.root)
        self.image_frame.grid(row=0, column=0, sticky="nsew")  # First image panel

        # Create a label for the first image
        self.label1 = Label(self.image_frame, text="Uncertainty Difference Map")
        self.label1.pack()

        # Create a canvas for the first image and annotation box
        self.canvas = Canvas(self.image_frame)
        self.canvas.pack(fill=tk.BOTH, expand=True)

        # Create a frame for the second image
        self.second_image_frame = tk.Frame(self.root)
        self.second_image_frame.grid(row=0, column=1, sticky="nsew")  # Second image panel

        # Create label for the second image title
        self.label2 = Label(self.second_image_frame, text="Summed CBED Patterns")
        self.label2.pack(fill=tk.BOTH, expand=True)

        # Create a label for the second image
        self.image_placeholder = Label(self.second_image_frame)
        self.image_placeholder.pack(fill=tk.BOTH, expand=True)

        # Create Default CBED Visibility Options

        self.CBED_cmap = 'jet'
        self.CBED_gb = 1
        self.CBED_log10 = True

        # Create Visibility Options Button
        self.options_button = Button(self.second_image_frame, text="Visibility Options", command=self.open_options_window)
        self.options_button.pack()

        # Extract and display the first image
        self.image_data = self.generate_image()

        # Store the original image size
        self.original_image_size = self.image_data.shape[:2]  # Store height and width

        self.display_image()

        # Bind the window resize event
        self.root.bind("<Configure>", self.on_resize)

        # Initialize rectangle for annotation box
        self.rect = None
        self.start_x = None
        self.start_y = None
        self.last_summed_pattern = None  # Store last valid summed pattern

        # Bind mouse events to the canvas for rectangle drawing
        self.canvas.bind("<Button-1>", self.on_button_press)
        self.canvas.bind("<B1-Motion>", self.on_mouse_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_button_release)

    def open_options_window(self):
        # Create a new top-level window for options
        self.options_window = tk.Toplevel(self.root)
        self.options_window.title("Visibility Options")

        # Add UI components for visibility options
        self.add_visibility_options(self.options_window)

    def generate_image(self):
        # Extract the last CBED_diff_history data
        image = self.sparse.inpaint_CBED_diff_history[-1].T
        image = 255 * ((image - np.min(image)) / (np.max(image) - np.min(image)))

        # Scale to 0-255 range and convert to uint8
        return np.clip(image, 0, 255).astype(np.uint8)

    def display_image(self):
        # Create a PIL image from the numpy array
        img = Image.fromarray(self.image_data)
        self.resize_and_display(img)

    def resize_and_display(self, img):
        # Get current dimensions of the window
        window_width = self.root.winfo_width() // 2  # Adjust to half width for the left image
        window_height = self.root.winfo_height()

        # Check for valid dimensions
        if window_width <= 0 or window_height <= 0:
            return  # Do not proceed if dimensions are invalid

        # Calculate new dimensions with aspect ratio
        aspect_ratio = img.width / img.height
        if window_width / aspect_ratio <= window_height:
            new_width = window_width
            new_height = int(window_width / aspect_ratio)
        else:
            new_height = window_height
            new_width = int(window_height * aspect_ratio)

        # Ensure new dimensions are greater than 0
        new_width = max(1, new_width)
        new_height = max(1, new_height)

        # Resize without smoothing
        img_resized = img.resize((new_width, new_height), Image.NEAREST)
        self.tk_image = ImageTk.PhotoImage(img_resized)

        # Clear previous image and draw the new one
        self.canvas.delete("all")  # Clear any existing images
        self.canvas.create_image(0, 0, anchor=tk.NW, image=self.tk_image)
        self.canvas.config(width=new_width, height=new_height)
    
    def on_resize(self, event):
        # Resize the images and ensure they fit correctly
        if self.rect:  # Only update if the rectangle exists
            self.update_summed_patterns_with_resize()
        self.display_image()

    def on_button_press(self, event):
        # Clear the previous rectangle if it exists
        if self.rect:
            self.canvas.delete(self.rect)
        
        # Store the starting position of the rectangle
        self.start_x = event.x
        self.start_y = event.y
        
        # Create the rectangle (initially of size 0)
        self.rect = self.canvas.create_rectangle(self.start_x, self.start_y, self.start_x, self.start_y, outline='red', width=2)

    def on_mouse_drag(self, event):
        # Update the rectangle's coordinates as the user drags the mouse
        self.canvas.coords(self.rect, self.start_x, self.start_y, event.x, event.y)

    def on_button_release(self, event):
        # Get the coordinates of the rectangle
        x1, y1, x2, y2 = self.canvas.coords(self.rect)
        if (x1 == x2) or (y1 == y2):  # Prevent updating if no area is selected
            return

        # Calculate widths and heights to scale back to original
        resized_width = self.canvas.winfo_width()
        resized_height = self.canvas.winfo_height()

        original_width, original_height = self.original_image_size
        width_scale = original_width / resized_width
        height_scale = original_height / resized_height

        adjusted_x1 = int(x1 * width_scale)
        adjusted_y1 = int(y1 * height_scale)
        adjusted_x2 = int(x2 * width_scale)
        adjusted_y2 = int(y2 * height_scale)

        self.calculate_summed_cbed_patterns(adjusted_x1, adjusted_y1, adjusted_x2, adjusted_y2)
        print(f"Original Coordinates: {x1}, {y1}, {x2}, {y2}")
        print(f"Adjusted Coordinates: {adjusted_x1}, {adjusted_y1}, {adjusted_x2}, {adjusted_y2}")

    def calculate_summed_cbed_patterns(self, x1, y1, x2, y2):
        # Convert canvas coordinates to x, y pixel positions
        x_start = int(min(x1, x2))
        y_start = int(min(y1, y2))
        x_end = int(max(x1, x2))
        y_end = int(max(y1, y2))

        # Initialize a canvas to display the summed patterns
        summed_pattern = None

        # Loop through the ROI and sum the CBED patterns
        for x in range(x_start, x_end):
            for y in range(y_start, y_end):
                try:
                    # Access the dataset
                    data = np.copy(self.sparse.exp_dataset[(x, y)]['data'])
                    data = data[self.sparse.crop_detector[0]:self.sparse.crop_detector[1],
                                 self.sparse.crop_detector[2]:self.sparse.crop_detector[3]]
                    if summed_pattern is None:
                        summed_pattern = data.copy()  # Initialize the summed pattern
                    else:
                        summed_pattern += data
                except KeyError:
                    continue  # Ignore missing keys

        # If no valid data was summed, create a black image
        if summed_pattern is None or np.all(summed_pattern == 0):
            summed_pattern = np.zeros_like(self.image_data)  # Assuming the same shape as input image
        else:
            # Apply logarithmic scale and normalize
            if self.CBED_log10 == True:            
                epsilon = 1e-10
                summed_pattern = np.log10(summed_pattern + epsilon)
                summed_pattern = np.nan_to_num(summed_pattern)

            if self.CBED_gb != 0:
                summed_pattern = ND.gaussian_filter(summed_pattern, self.CBED_gb)

            # Normalize summed pattern for display
            summed_min = np.min(summed_pattern)
            summed_max = np.max(summed_pattern)

            if summed_max - summed_min > 0:
                summed_pattern = 255 * (summed_pattern - summed_min) / (summed_max - summed_min)
            else:
                summed_pattern = np.zeros_like(summed_pattern)

        # Ensure the resulting image is in the correct format
        summed_pattern = np.clip(summed_pattern, 0, 255).astype(np.uint8)

        self.last_summed_pattern = summed_pattern  # Save the newly computed summed pattern

        # Create a colormap for the summed pattern
        colored_summed_pattern = self.apply_colormap(summed_pattern)

        # Create an image from the colored summed pattern
        img_summed = Image.fromarray(colored_summed_pattern)

        # Resize image for the second placeholder
        self.display_summed_patterns(img_summed)        

    def apply_colormap(self, data):
        # Use matplotlib to apply a colormap
        colormap = plt.get_cmap(self.CBED_cmap)
        colored_data = colormap(data / 255.0)  # Normalize to 0-1 for colormap
        return (colored_data[:, :, :-1] * 255).astype(np.uint8)  # Remove alpha and convert to uint8

    def display_summed_patterns(self, img):
        # Resize based on the left image size
        if hasattr(self, 'tk_image'):
            left_image = self.tk_image._PhotoImage__photo  
            new_width = left_image.width()
            new_height = left_image.height()
            img_resized = img.resize((new_width, new_height), Image.NEAREST)
        else:
            img_resized = img.resize((200, 200), Image.NEAREST)

        self.tk_image2 = ImageTk.PhotoImage(img_resized)

        # Clear previous image and draw the new one in the second placeholder
        self.image_placeholder.config(image=self.tk_image2)

def update_summed_patterns(self, event=None):
    # Retrieve values from visibility options
    self.CBED_cmap = self.colormap_selector.get()
    self.CBED_gb = self.blur_scale.get()

    # Ensure rectangle is drawn
    if self.rect:
        # Update based on the rectangle coordinates
        x1, y1, x2, y2 = self.canvas.coords(self.rect)
        if (x1 != x2) and (y1 != y2):  # Ensure valid selection before updating
            self.calculate_summed_cbed_patterns(x1, y1, x2, y2)
    elif self.last_summed_pattern is not None:
        # If the options changed but no rectangle exists, reapply the last valid summed pattern with new options
        self.apply_last_summed_pattern()
    
    def apply_last_summed_pattern(self):
        # Apply the configured colormap and blur to the last summed pattern
        if self.CBED_gb != 0:
            self.last_summed_pattern = ND.gaussian_filter(self.last_summed_pattern, self.CBED_gb)

        # Normalize the image after blur
        summed_min = np.min(self.last_summed_pattern)
        summed_max = np.max(self.last_summed_pattern)

        if summed_max - summed_min > 0:
            self.last_summed_pattern = 255 * (self.last_summed_pattern - summed_min) / (summed_max - summed_min)
        else:
            self.last_summed_pattern = np.zeros_like(self.last_summed_pattern)

        # Ensure the resulting image is in the correct format
        self.last_summed_pattern = np.clip(self.last_summed_pattern, 0, 255).astype(np.uint8)

        # Create a colormap for the last summed pattern
        colored_summed_pattern = self.apply_colormap(self.last_summed_pattern)

        # Create an image from the colored summed pattern
        img_summed = Image.fromarray(colored_summed_pattern)

        # Resize image for the second placeholder
        self.display_summed_patterns(img_summed)

    def update_summed_patterns_with_resize(self):
        # Adjust the summed patterns display when the main window is resized
        if self.rect:  # Check if there is a valid rectangle
            x1, y1, x2, y2 = self.canvas.coords(self.rect)
            self.calculate_summed_cbed_patterns(x1, y1, x2, y2)

    def add_visibility_options(self, window):
        # Add colormap selector
        self.colormap_selector = ttk.Combobox(window, values=['jet', 'hot', 'cool'], state="readonly")
        self.colormap_selector.set("jet")
        self.colormap_selector.bind("<<ComboboxSelected>>", self.update_summed_patterns)  # Update on selection
        self.colormap_selector.pack()
        
        # Add Gaussian blur scalebar
        self.blur_scale = tk.Scale(window, from_=0, to=20, orient=tk.HORIZONTAL, label='Gaussian Blur')
        self.blur_scale.set(self.CBED_gb)  # Set default to current value
        self.blur_scale.bind("<ButtonRelease>", self.update_summed_patterns)  # Update on motion
        self.blur_scale.pack()

if __name__ == "__main__":
    # Load data from the .pkl save file
    filename = "D:\\data\\4dstem dynamic sampling 20250509\\test_sparse_20250509_MoS2cross.pkl"
    
    with open(filename, 'rb') as file:
        sparse = pickle.load(file)

    root = tk.Tk()
    root.geometry("1000x600")  # Adjusted size for two images
    app = DynamicSamplingReview(root, sparse)
    root.mainloop()
# %%
