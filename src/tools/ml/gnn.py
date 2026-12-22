"""Experimental graph neural network for bridge acceptance.

Nodes are contour arcs and edges are the same near-end pairs used by the
LightGBM model, plus the two structural neighbours along each contour.
Install torch from requirements-gnn.txt; the default pipeline never imports
this module.
"""
import random

import numpy as np
import torch
from torch import nn


class GNN(nn.Module):
    def __init__(self, features, hidden=32, rounds=2):
        super().__init__()
        self.features = features
        self.hidden = hidden
        self.rounds = rounds
        self.init = nn.Linear(2*features+2, hidden)
        self.candidate = nn.Linear(2*hidden+features, hidden)
        self.forward_mlp = nn.Linear(2*hidden, hidden)
        self.backward_mlp = nn.Linear(2*hidden, hidden)
        self.norms = nn.ModuleList(nn.LayerNorm(hidden) for _ in range(rounds))
        self.readout = nn.Sequential(nn.Linear(2*hidden+features, hidden), nn.ReLU(),
                                    nn.Linear(hidden, 1))

    def forward(self, batch):
        x, src, dst = batch["x"], batch["src"], batch["dst"]
        following, previous, n = batch["next"], batch["prev"], batch["n"]
        ones = torch.ones_like(src, dtype=torch.float)
        out_degree = torch.zeros(n).index_add_(0, src, ones)
        in_degree = torch.zeros(n).index_add_(0, dst, ones)
        out_sum = torch.zeros(n, self.features).index_add_(0, src, x)
        in_sum = torch.zeros(n, self.features).index_add_(0, dst, x)
        h = torch.relu(self.init(torch.cat([
            out_sum/out_degree.clamp(min=1)[:, None], in_sum/in_degree.clamp(min=1)[:, None],
            torch.log1p(out_degree)[:, None], torch.log1p(in_degree)[:, None]], 1)))
        for norm in self.norms:
            aggregate = torch.zeros_like(h)
            count = torch.zeros(n)
            message = self.candidate(torch.cat([h[src], h[dst], x], 1))
            aggregate.index_add_(0, dst, message)
            aggregate.index_add_(0, src, message)
            count.index_add_(0, dst, ones)
            count.index_add_(0, src, ones)
            message = self.forward_mlp(torch.cat([h, h[following]], 1))
            aggregate.index_add_(0, following, message)
            count.index_add_(0, following, torch.ones(n))
            message = self.backward_mlp(torch.cat([h, h[previous]], 1))
            aggregate.index_add_(0, previous, message)
            count.index_add_(0, previous, torch.ones(n))
            h = norm(h+torch.relu(aggregate/count.clamp(min=1)[:, None]))
        return self.readout(torch.cat([h[src], h[dst], x], 1)).squeeze(1)

    def save(self, path):
        torch.save({"state": self.state_dict(), "features": self.features,
                    "hidden": self.hidden, "rounds": self.rounds}, path)

    @classmethod
    def load(cls, path):
        saved = torch.load(path, map_location="cpu", weights_only=True)
        model = cls(saved["features"], saved["hidden"], saved["rounds"])
        model.load_state_dict(saved["state"])
        return model

    def predict_graph(self, graph):
        """Same interface as a LightGBM Booster, so the cutter is unchanged."""
        self.eval()
        with torch.no_grad():
            return torch.sigmoid(self(collate([(graph, None)]))).numpy()


def collate(items):
    """Join independent glyph graphs into one disconnected batch."""
    x, src, dst, following, previous, labels = [], [], [], [], [], []
    offset = 0
    for graph, label in items:
        if not len(graph.i):
            continue
        x.append(torch.as_tensor(graph.x))
        src.append(torch.as_tensor(graph.i)+offset)
        dst.append(torch.as_tensor(graph.j)+offset)
        following.append(torch.as_tensor(graph.next)+offset)
        previous.append(torch.as_tensor(graph.prev)+offset)
        if label is not None:
            labels.append(torch.as_tensor(label, dtype=torch.float))
        offset += len(graph.length)
    if not x:
        raise ValueError("no candidate bridges in this glyph")
    batch = dict(x=torch.cat(x), src=torch.cat(src), dst=torch.cat(dst),
                 next=torch.cat(following), prev=torch.cat(previous), n=offset)
    if labels:
        batch["y"] = torch.cat(labels)
    return batch


def auc(labels, scores):
    order = np.argsort(scores)
    ranks = np.empty(len(scores))
    ranks[order] = np.arange(1, len(scores)+1)
    positive = labels == 1
    n1, n0 = positive.sum(), (~positive).sum()
    if not n1 or not n0:
        return float("nan")
    return (ranks[positive].sum()-n1*(n1+1)/2)/(n1*n0)


def average_precision(labels, scores):
    order = np.argsort(-scores)
    hits = labels[order]
    precision = np.cumsum(hits)/np.arange(1, len(hits)+1)
    return float((precision*hits).sum()/max(1, hits.sum()))


def train(examples, log, epochs=40, hidden=32, rounds=2, batch_size=16, seed=42):
    torch.manual_seed(seed)
    examples = [e for e in examples if len(e[2].i)]
    if not examples:
        raise SystemExit("No graph examples with candidate edges.")
    shuffled = examples[:]
    random.Random(seed).shuffle(shuffled)
    split = max(1, int(.9*len(shuffled)))
    training = [(graph, labels) for _, _, graph, labels in shuffled[:split]]
    validation = [(graph, labels) for _, _, graph, labels in shuffled[split:]] or training
    model = GNN(examples[0][2].x.shape[1], hidden, rounds)
    positive = sum(int(np.sum(labels)) for _, labels in training)
    total = sum(len(labels) for _, labels in training)
    weight = torch.tensor(min(10., max(1., (total-positive)/max(1, positive))))
    optimizer = torch.optim.Adam(model.parameters(), lr=3e-3, weight_decay=1e-4)
    loss_fn = nn.BCEWithLogitsLoss(pos_weight=weight)
    best, best_loss, patience = None, float("inf"), 0
    generator = random.Random(seed)
    print(f"GNN: {len(training)} training and {len(validation)} validation characters, "
          f"{total} edges, {positive} accepted", flush=True)
    for epoch in range(epochs):
        model.train()
        order = training[:]
        generator.shuffle(order)
        for start in range(0, len(order), batch_size):
            batch = collate(order[start:start+batch_size])
            optimizer.zero_grad()
            loss = loss_fn(model(batch), batch["y"])
            loss.backward()
            optimizer.step()
        model.eval()
        with torch.no_grad():
            batch = collate(validation)
            logits = model(batch)
            val_loss = float(nn.functional.binary_cross_entropy_with_logits(logits, batch["y"]))
            score = auc(batch["y"].numpy(), torch.sigmoid(logits).numpy())
        if val_loss < best_loss-1e-4:
            best, best_loss, patience = {k: v.clone() for k, v in model.state_dict().items()}, val_loss, 0
        else:
            patience += 1
        if epoch % 5 == 0 or patience == 0:
            print(f"  epoch {epoch+1}: validation loss {val_loss:.4f}, AUC {score:.4f}", flush=True)
        if patience >= 8:
            break
    model.load_state_dict(best)
    model.eval()
    return model


if __name__ == "__main__":
    raise SystemExit(__doc__)
