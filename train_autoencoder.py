from torch import nn, optim
import tqdm
import torch
import numpy as np
import matplotlib.pyplot as plt
import os
import torch.nn.functional as F

def general_train(model, in_sample, out_sample, train_loader, test_loader, number_of_epochs, criterion, optimizer, device):
  loss_history = []
  for epoch in range(number_of_epochs):
    model.train()
    running_loss = 0.0
    progress_bar = tqdm(train_loader, desc=f"Epoch [{epoch+1}/{number_of_epochs}]", unit="batch")
    for di, data in enumerate(progress_bar):

        inputs, labels = in_sample(data), out_sample(data)  # Ignore labels since this is an autoencoder

        optimizer.zero_grad()  # Zero the gradients

        # Forward pass
        outputs = model(inputs)
        loss = criterion(outputs, labels.to(device))  # Compare output with input
        #loss = loss*((1-labels.to("cuda"))*0.5+0.5)

        # Backward pass and optimization
        loss.backward()
        optimizer.step()

        running_loss += loss.item()

    # Record and print the average loss for this epoch
        epoch_loss = running_loss / (di+1)

        progress_bar.set_postfix(loss=f'Epoch [{epoch+1}/{number_of_epochs}], Batch {di}/{len(train_loader)} Loss: {epoch_loss:.5f}')
    test_loss = 0.0
    model.eval()
    for data in test_loader:
        inputs, labels = in_sample(data), out_sample(data)
        with torch.no_grad():
            outputs = model(inputs)
            loss = criterion(outputs, labels.to(device))
        test_loss += loss.item()
    print(f'Epoch [{epoch+1}/{num_epochs}], Test Loss: {test_loss / len(test_loader):.5f}')
    loss_history.append([epoch_loss, test_loss/len(test_loader)])
  return model, loss_history

class ConvAutoencoder(nn.Module):
    def __init__(self, hidden):
        super(ConvAutoencoder, self).__init__()

        # Encoder: Convolutional layers with pooling to reduce spatial dimensions
        self.encoder = nn.Sequential(
            nn.Conv2d(1, 16, kernel_size=3, padding=1),  # Output: (16, 64, 64)
            nn.ReLU(True),
            nn.MaxPool2d(2, 2),
            nn.Conv2d(16, 16, kernel_size=3, padding=1),  # Output: (16, 64, 64)
            nn.ReLU(True),
            nn.MaxPool2d(2, 2),                          # Output: (16, 32, 32)
            nn.Conv2d(16, 32, kernel_size=3, padding=1), # Output: (32, 32, 32)
            nn.ReLU(True),
            nn.MaxPool2d(2, 2),                          # Output: (32, 16, 16)
            nn.Flatten(),                                # Flatten to prepare for the linear layer
            nn.Linear(32 * 16 * 16, hidden)                  # Latent space of 16 dimensions
        )

        # Decoder: Transpose convolutional layers to reconstruct the original image
        self.decoder = nn.Sequential(
            nn.Linear(hidden, 32 * 16 * 16),                 # Expand from latent space to 32 * 16 * 16
            nn.ReLU(True),
            nn.Unflatten(1, (32, 16, 16)),                # Reshape back to (32, 16, 16)
            nn.ConvTranspose2d(32, 16, kernel_size=3, stride=2, padding=1, output_padding=1),  # Output: (16, 32, 32)
            nn.ReLU(True),
            nn.ConvTranspose2d(16, 16, kernel_size=3, stride=2, padding=1, output_padding=1),  # Output: (16, 32, 32)
            nn.ReLU(True),
            nn.ConvTranspose2d(16, 1, kernel_size=3, stride=2, padding=1, output_padding=1),   # Output: (1, 64, 64)
            nn.Sigmoid()                                # Output in range [0, 1]
        )

    def forward(self, x):
        latent_space = self.encoder(x)
        reconstructed = self.decoder(latent_space)
        return reconstructed
