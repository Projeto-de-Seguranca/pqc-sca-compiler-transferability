"""CNN 1D para os traços, com a interface do MLPClassifier usada em attack.py.

Arquitetura pequena no estilo das CNNs "metodológicas" de DL-SCA (Zaid et al., 2019):
dois blocos conv + batch norm + ReLU + average pooling, seguidos de duas camadas densas.
O pooling dá alguma invariância a deslocamento, que é o que interessa para transferência.
"""
import numpy as np
import torch
from torch import nn

N_CLASSES = 256


class CNN:
    def __init__(self, seed=0, epochs=30, batch=128, lr=1e-3, patience=4):
        self.seed, self.epochs, self.batch, self.lr, self.patience = seed, epochs, batch, lr, patience
        self.classes_ = np.arange(N_CLASSES)
        self.net = None

    def _build(self, n_samples):
        torch.manual_seed(self.seed)
        self.net = nn.Sequential(
            nn.Conv1d(1, 8, 11, padding=5), nn.BatchNorm1d(8), nn.ReLU(), nn.AvgPool1d(2),
            nn.Conv1d(8, 16, 11, padding=5), nn.BatchNorm1d(16), nn.ReLU(), nn.AvgPool1d(2),
            nn.Flatten(),
            nn.Linear(16 * (n_samples // 4), 200), nn.ReLU(),
            nn.Linear(200, N_CLASSES),
        )
        self.opt = torch.optim.Adam(self.net.parameters(), lr=self.lr)
        self.gen = torch.Generator().manual_seed(self.seed)  # um só gerador: cada época embaralha diferente

    @staticmethod
    def _tensors(x, y=None):
        tx = torch.as_tensor(np.asarray(x, dtype=np.float32)).unsqueeze(1)
        return tx if y is None else (tx, torch.as_tensor(np.asarray(y, dtype=np.int64)))

    def _epoch(self, tx, ty, gen):
        self.net.train()
        for idx in torch.randperm(len(tx), generator=gen).split(self.batch):
            self.opt.zero_grad()
            nn.functional.cross_entropy(self.net(tx[idx]), ty[idx]).backward()
            self.opt.step()

    def _loss(self, tx, ty):
        self.net.eval()
        with torch.no_grad():
            return float(nn.functional.cross_entropy(self.net(tx), ty))

    def fit(self, x, y):
        """Treina do zero, com early stopping em 10% dos dados (como o MLP)."""
        self._build(x.shape[1])
        n_val = max(1, len(x) // 10)
        tx, ty = self._tensors(x, y)
        tx, ty, vx, vy = tx[n_val:], ty[n_val:], tx[:n_val], ty[:n_val]
        best, bad = np.inf, 0
        best_state = {k: v.clone() for k, v in self.net.state_dict().items()}
        for _ in range(self.epochs):
            self._epoch(tx, ty, self.gen)
            loss = self._loss(vx, vy)
            if loss < best - 1e-4:
                best, bad = loss, 0
                best_state = {k: v.clone() for k, v in self.net.state_dict().items()}
            else:
                bad += 1
                if bad >= self.patience:
                    break
        self.net.load_state_dict(best_state)
        return self

    def partial_fit(self, x, y):
        """Uma época sobre (x, y), continuando de onde o modelo está (fine-tuning)."""
        self._epoch(*self._tensors(x, y), self.gen)
        return self

    def predict_proba(self, x):
        self.net.eval()
        with torch.no_grad():
            return torch.softmax(self.net(self._tensors(x)), dim=1).numpy()
