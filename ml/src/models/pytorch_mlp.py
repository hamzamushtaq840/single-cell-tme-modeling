import numpy as np
from sklearn.base import BaseEstimator, ClassifierMixin
import torch
import torch.nn as nn

# compact regularized pytorch mlp wrapper for sklearn pipeline
class CompactPyTorchMLP(BaseEstimator, ClassifierMixin):
    def __init__(
        self,
        hidden_dim=8,
        dropout=0.5,
        weight_decay=0.1,
        lr=0.01,
        epochs=150,
        random_state=42,
    ):
        self.hidden_dim = hidden_dim
        self.dropout = dropout
        self.weight_decay = weight_decay
        self.lr = lr
        self.epochs = epochs
        self.random_state = random_state

    def fit(self, X, y):
        torch.manual_seed(self.random_state)
        np.random.seed(self.random_state)

        self.classes_ = np.unique(y)
        X_t = torch.tensor(np.asarray(X, dtype=np.float32))
        y_t = torch.tensor(np.asarray(y, dtype=np.float32)).unsqueeze(1)

        # 1 small hidden layer + high dropout so it doesnt memorize small n
        self.net_ = nn.Sequential(
            nn.Linear(X_t.shape[1], self.hidden_dim),  # 10 inputs -> 8 hidden neurons
            nn.LeakyReLU(0.1),                         # activation (avoids dead zero-gradients)
            nn.Dropout(self.dropout),                  # randomly mutes 4 of the 8 neurons per epoch
            nn.Linear(self.hidden_dim, 1),             # 8 hidden neurons -> 1 raw score (logit)
        )

        # just like class_weight="balanced", so it punishes minority patients twice as costly
        n_pos = max(float(y_t.sum()), 1.0)
        n_neg = max(float(len(y_t) - n_pos), 1.0)
        criterion = nn.BCEWithLogitsLoss(pos_weight=torch.tensor([n_neg / n_pos]))
        optimizer = torch.optim.AdamW(
            self.net_.parameters(), lr=self.lr, weight_decay=self.weight_decay
        )

        self.net_.train()
        for _ in range(self.epochs):
            optimizer.zero_grad()
            loss = criterion(self.net_(X_t), y_t)
            loss.backward()
            optimizer.step()

        # turns dropout off for validation test
        self.net_.eval()
        return self

    def predict_proba(self, X):
        self.net_.eval()
        X_t = torch.tensor(np.asarray(X, dtype=np.float32))
        # disables gradient tracking
        with torch.no_grad():
            # here we convert raw logit scores to sigmoid which are between 0 and 1
            probs_pos = torch.sigmoid(self.net_(X_t)).squeeze(1).numpy()
        return np.column_stack([1.0 - probs_pos, probs_pos])

    def predict(self, X):
        return (self.predict_proba(X)[:, 1] >= 0.5).astype(int)


def build_pytorch_mlp():
    return CompactPyTorchMLP(
        hidden_dim=8,
        dropout=0.5,
        weight_decay=0.1,
        lr=0.001,
        epochs=200,
        random_state=42,
    )