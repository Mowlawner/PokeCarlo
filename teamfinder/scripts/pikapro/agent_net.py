"""The policy network of train_bss.py (an MLP with masked logits) and a loader for its checkpoints."""
import torch
import torch.nn as nn


class Agent(nn.Module):
    def __init__(self, obs_size: int, n_actions: int, hidden: int = 256):
        super().__init__()
        self.body = nn.Sequential(nn.Linear(obs_size, hidden), nn.Tanh(), nn.Linear(hidden, hidden), nn.Tanh())
        self.pi = nn.Linear(hidden, n_actions)
        self.v = nn.Linear(hidden, 1)

    def forward(self, x, mask):
        h = self.body(x)
        return torch.distributions.Categorical(logits=self.pi(h).masked_fill(~mask, -1e9)), self.v(h).squeeze(-1)


def load(path: str, obs_size: int = 1688, n_actions: int = 135, hidden: int = 256, device: str = "cpu") -> Agent:
    ck = torch.load(path, map_location=device, weights_only=False)
    a = Agent(obs_size, n_actions, hidden).to(device)
    a.load_state_dict(ck["model"])
    return a.eval()
