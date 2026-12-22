"""Experimental pointer network for stroke order.

Each stroke is a token built from its pen polyline. A Transformer encoder
contextualizes the tokens and a GRU pointer decoder emits them one at a time.
Trained on the writing order of the labeled graphics data. Install torch from
requirements-gnn.txt; the default pipeline never imports this module.
"""
import random
from pathlib import Path

import numpy as np
import torch
from torch import nn

POINTS = 8


def resample(points, count=POINTS):
    points = np.asarray(points, float)
    if len(points) == 1:
        return np.repeat(points, count, axis=0)
    distance = np.r_[0, np.cumsum(np.linalg.norm(np.diff(points, axis=0), axis=1))]
    keep = np.r_[True, np.diff(distance) > 0]
    distance, points = distance[keep], points[keep]
    if len(points) == 1:
        return np.repeat(points, count, axis=0)
    t = np.linspace(0, distance[-1], count)
    return np.stack([np.interp(t, distance, axis) for axis in points.T], 1)


def encode(medians):
    """Normalize all strokes of one glyph to a common box, then tokenize."""
    points = np.concatenate([np.asarray(m, float) for m in medians])
    low = points.min(0)
    span = np.maximum(np.ptp(points, axis=0), 1)
    tokens = []
    for median in medians:
        line = resample((np.asarray(median, float)-low)/span)
        delta = line[-1]-line[0]
        length = np.linalg.norm(delta)
        direction = delta/max(length, 1e-9)
        box = np.r_[line.min(0), line.max(0)]
        tokens.append(np.r_[line.ravel(), box, line.mean(0), length, direction,
                            (box[2]-box[0])/(box[3]-box[1]+1e-6)].astype(np.float32))
    return np.asarray(tokens)


class PointerOrder(nn.Module):
    def __init__(self, features, hidden=64, heads=4, layers=2, dropout=.1):
        super().__init__()
        self.features, self.hidden = features, hidden
        self.input = nn.Linear(features, hidden)
        layer = nn.TransformerEncoderLayer(hidden, heads, 2*hidden, dropout,
                                           batch_first=True, norm_first=True)
        self.encoder = nn.TransformerEncoder(layer, layers)
        self.cell = nn.GRUCell(hidden, hidden)
        self.key = nn.Linear(hidden, hidden)
        self.query = nn.Linear(hidden, hidden)
        self.start = nn.Parameter(torch.zeros(hidden))

    def order(self, medians):
        return predict_order(self, medians)

    def forward(self, x, mask, target=None):
        memory = self.encoder(self.input(x), src_key_padding_mask=~mask)
        keys = self.key(memory)
        batch, count = mask.shape
        state = self.start.expand(batch, -1)
        available = mask.clone()
        losses, chosen_all = [], []
        rows = torch.arange(batch)
        for step in range(count):
            scores = (self.query(state)[:, None, :]*keys).sum(-1)/self.hidden**.5
            scores = scores.masked_fill(~available, -1e9)
            if target is None:
                chosen = scores.argmax(1)
            else:
                # Padded steps use a placeholder class; their loss is masked out.
                chosen = target[:, step].clamp(min=0)
                losses.append(nn.functional.cross_entropy(scores, chosen, reduction="none"))
            chosen_all.append(chosen)
            state = self.cell(memory[rows, chosen], state)
            available[rows, chosen] = False
        if target is None:
            return torch.stack(chosen_all, 1)
        lengths = mask.sum(1)
        weights = (torch.arange(count)[None, :] < lengths[:, None]).float()
        return (torch.stack(losses, 1)*weights).sum()/weights.sum()


def batch(sequences, targets=None):
    lengths = [len(s) for s in sequences]
    width = max(lengths)
    features = sequences[0].shape[1]
    x = torch.zeros((len(sequences), width, features))
    mask = torch.zeros((len(sequences), width), dtype=torch.bool)
    for i, (token, length) in enumerate(zip(sequences, lengths)):
        x[i, :length] = torch.as_tensor(token)
        mask[i, :length] = True
    target = None
    if targets is not None:
        target = torch.full((len(sequences), width), -1, dtype=torch.long)
        for i, order in enumerate(targets):
            target[i, :len(order)] = torch.as_tensor(order)
    return x, mask, target


def train(sequences, epochs=60, batch_size=64, seed=42):
    torch.manual_seed(seed)
    items = [(encode(medians), list(range(len(medians)))) for medians in sequences if len(medians) > 1]
    if not items:
        raise SystemExit("No multi-stroke sequences to train on.")
    shuffled = items[:]
    random.Random(seed).shuffle(shuffled)
    split = max(1, int(.85*len(shuffled)))
    training, validation = shuffled[:split], shuffled[split:] or shuffled
    model = PointerOrder(items[0][0].shape[1])
    optimizer = torch.optim.Adam(model.parameters(), lr=1e-3, weight_decay=1e-4)
    generator = random.Random(seed)
    best, best_loss, patience = None, float("inf"), 0
    print(f"Sequence model: {len(training)} training and {len(validation)} validation characters",
          flush=True)
    for epoch in range(epochs):
        model.train()
        order = training[:]
        generator.shuffle(order)
        for start in range(0, len(order), batch_size):
            chunk = order[start:start+batch_size]
            x, mask, target = batch([c[0] for c in chunk], [c[1] for c in chunk])
            optimizer.zero_grad()
            loss = model(x, mask, target)
            loss.backward()
            optimizer.step()
        model.eval()
        with torch.no_grad():
            x, mask, target = batch([c[0] for c in validation], [c[1] for c in validation])
            loss = float(model(x, mask, target))
            exact, tau = score(model(x, mask), [c[1] for c in validation])
        if loss < best_loss-1e-4:
            best = {k: v.clone() for k, v in model.state_dict().items()}
            best_loss, patience = loss, 0
        else:
            patience += 1
        if epoch % 10 == 0 or patience == 0:
            print(f"  epoch {epoch+1}: validation loss {loss:.4f}, exact {exact:.3f}, tau {tau:.3f}",
                  flush=True)
        if patience >= 12:
            break
    model.load_state_dict(best)
    model.eval()
    return model


def positions(order):
    rank = np.empty(len(order), int)
    rank[np.asarray(order)] = np.arange(len(order))
    return rank


def kendall(predicted, truth):
    a, b = positions(predicted), positions(truth)
    pairs = [(i, j) for i in range(len(a)) for j in range(i+1, len(a))]
    if not pairs:
        return 1.
    agree = sum((a[i]-a[j])*(b[i]-b[j]) > 0 for i, j in pairs)
    return agree/len(pairs)


def score(predicted, truth):
    trimmed = [p[:len(t)] for p, t in zip(predicted.tolist(), truth)]
    exact = np.mean([p == list(t) for p, t in zip(trimmed, truth)])
    taus = [kendall(p, t) for p, t in zip(trimmed, truth)]
    return float(exact), float(np.mean(taus))


def predict_order(model, medians):
    """Predict a permutation of the supplied pen polylines."""
    if len(medians) < 2:
        return list(range(len(medians)))
    x, mask, _ = batch([encode(medians)])
    with torch.no_grad():
        chosen = model(x, mask)[0].tolist()
    return chosen[:int(mask.sum())]


def save(model, path):
    torch.save({"state": model.state_dict(), "features": model.features,
                "hidden": model.hidden}, path)


def load(path):
    saved = torch.load(path, map_location="cpu", weights_only=True)
    model = PointerOrder(saved["features"], saved["hidden"])
    model.load_state_dict(saved["state"])
    model.eval()
    return model


if __name__ == "__main__":
    import argparse
    import ml

    parser = argparse.ArgumentParser(description="Train the stroke-order pointer model.")
    ml.inputs.arguments(parser)
    parser.add_argument("--characters", type=int, default=2000)
    parser.add_argument("--epochs", type=int, default=60)
    parser.add_argument("--save", type=Path, default=Path(__file__).with_name("bridges-order.pt"))
    args = parser.parse_args()
    sources = [ml.inputs.resolve(args, k) for k in ("hanzi", "hans", "hant", "ja")]
    data = ml.read_data(sources)
    examples = list(ml.training_examples(data[:3], args.characters, set(ml.UNSEEN+ml.COMPLEX)))
    model = train([[median for _, median in data[k][c]] for c, k, _, _ in examples],
                  epochs=args.epochs)
    save(model, args.save)
    print("Saved", args.save)
