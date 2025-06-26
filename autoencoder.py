import torch
from torch.utils.data import DataLoader, TensorDataset, Subset
import numpy as np
import torch.nn as nn
import torch.optim as optim
from tqdm import tqdm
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
    
def general_train(model, in_sample, out_sample, train_loader, test_loader, number_of_epochs, criterion, optimizer, device, early_stop_criterion = None):
  torch.cuda.empty_cache()  # Clear GPU memory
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
    print(f'Epoch [{epoch+1}/{number_of_epochs}], Test Loss: {test_loss / len(test_loader):.5f}')
    loss_history.append([epoch_loss, test_loss/len(test_loader)])
    if early_stop_criterion:
      if epoch > 5 and test_loss/len(test_loader)/loss_history[-5][1] > early_stop_criterion:
        print(f"Early stopping at epoch {epoch+1} with test loss {test_loss / len(test_loader):.5f}")
        model.eval()
        break
  model.eval()
  return model, loss_history

def train_autoencoder(all_acquired_cbeds_transformed, latent_dim, early_stop_criterion = 0.99):

  final_tensor_train_temp = torch.from_numpy(all_acquired_cbeds_transformed).unsqueeze(1)

  print('final_train_temp shape', final_tensor_train_temp.shape)
  dataset = TensorDataset(final_tensor_train_temp, final_tensor_train_temp)
  indices = torch.randperm(len(final_tensor_train_temp))
  train_size = int(0.9*len(final_tensor_train_temp))
  # Split the indices into training and test sets
  train_indices = indices[:train_size]  # First 90% for training
  test_indices = indices[train_size:]   # Last 10% for testing

  # Use the indices to split the data
  train_data = Subset(dataset, train_indices)
  test_data = Subset(dataset, test_indices)
  loss_history = []
  train_loader = DataLoader(train_data, batch_size=64, shuffle=True)
  test_loader = DataLoader(test_data, batch_size=64, shuffle=False)
  from tqdm import tqdm
  device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
  conv_autoencoder = ConvAutoencoder(latent_dim).to(device)
  criterion = nn.MSELoss()
  optimizer = optim.Adam(conv_autoencoder.parameters(), lr=0.002)
  ae_in_sample = lambda data: data[0].float().to(device)
  ae_out_sample = lambda data: data[1].float().to(device)
  num_epochs = 200

  conv_autoencoder, loss_history =  general_train(model = conv_autoencoder,
                                               in_sample = ae_in_sample,
                                               out_sample = ae_out_sample,
                                               train_loader = train_loader,
                                               test_loader = test_loader,
                                               number_of_epochs = num_epochs,
                                               criterion = criterion,
                                               optimizer = optimizer,
                                               device='cuda',
                                               early_stop_criterion=early_stop_criterion)
  return conv_autoencoder

def encode_all(data, conv_autoencoder):
  if not type(data) == torch.Tensor:
    data = torch.from_numpy(data).float().to("cuda")
  if len(data.shape) == 2:
    data = data.unsqueeze(0).unsqueeze(0)
  elif len(data.shape) == 3:
    data = data.unsqueeze(1)
  
  encoder_loader = DataLoader(TensorDataset(data), batch_size=32, shuffle=False)
  ret = []
  for batch in encoder_loader:
     encoded_batch = conv_autoencoder.encoder(batch[0].float().to("cuda"))
     ret.append(encoded_batch.detach().to("cpu").numpy())
  ret = np.concatenate(ret, axis=0)
    
  return ret

def decode_all(data, conv_autoencoder):
  if not type(data) == torch.Tensor:
    data = torch.from_numpy(data).float().to("cuda")

  decoder_loader = DataLoader(TensorDataset(data), batch_size=32, shuffle=False)
  ret = []
  for batch in decoder_loader:
     decoded_batch = conv_autoencoder.decoder(batch[0].float().to("cuda")).squeeze()
     ret.append(decoded_batch.detach().to("cpu").numpy())
  ret = np.concatenate(ret, axis=0)

  return ret