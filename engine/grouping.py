"""Grouping methods.

online()  = our system. Goes through notifications in time order. For each one:
            score every open group, join the best one if score >= tau, else start a new group.

  score = alpha * text similarity to the group's average
        + beta  * keyword overlap with a group member
        + gamma * shared person with a group member
        - delta * time since the group's last item (0..1, full after 6 hours)

  A group "closes" (stops accepting items) after close_h hours with nothing new.

Baselines: flat (no grouping), by_app (simplified app stacks), oracle (whole-history clustering).
"""
from dataclasses import asdict, dataclass

import numpy as np


@dataclass(frozen=True)
class Params:
    tau: float = 0.5      # threshold to join a group
    alpha: float = 1.0    # text similarity weight
    beta: float = 0.0     # keyword weight
    gamma: float = 0.0    # people weight
    delta: float = 0.0    # time-gap penalty weight
    close_h: float = 6.0  # hours of silence before a group closes
    link: str = "avg"     # "avg": compare with the group average; "max": with the best-matching member

    def __post_init__(self):
        if self.link not in ("avg", "max"):
            raise ValueError("link must be avg or max")
        if not all(np.isfinite(v) for v in (self.tau, self.alpha, self.beta, self.gamma, self.delta, self.close_h)):
            raise ValueError("Grouping parameters must be finite")
        if self.close_h < 0 or min(self.alpha, self.beta, self.gamma, self.delta) < 0:
            raise ValueError("Weights and group lifetime must be nonnegative")

    def as_dict(self):
        return asdict(self)


def online(history, p):
    """Our system. Returns a group number for each notification."""
    n, S, E, P, t = history.n, history.S, history.E, history.P, history.t
    member = np.zeros((n, n), bool)  # member[g, i] = notification i is in group g
    sqnorm = np.zeros(n)              # |sum of member embeddings|^2, for the group average
    last = np.zeros(n)                # time of each group's newest item
    labels = np.empty(n, int)
    ng = 0                            # number of groups so far
    for i in range(n):
        best = -1
        if ng:
            m = member[:ng]
            dt = t[i] - last[:ng]
            if p.link == "avg":
                cos = (m @ S[i]) / np.sqrt(np.maximum(sqnorm[:ng], 1e-9))  # similarity to group average
                s = p.alpha * cos
                if p.beta:
                    s = s + p.beta * np.where(m, E[i], 0).max(1)
                if p.gamma:
                    s = s + p.gamma * np.where(m, P[i], 0).max(1)
            else:  # score against each member, keep the best member
                pair = p.alpha * S[i] + p.beta * E[i] + p.gamma * P[i]
                s = np.where(m, pair, -np.inf).max(1)
            if p.delta:
                s = s - p.delta * np.minimum(dt / 6, 1)
            s[dt > p.close_h] = -np.inf  # closed groups
            g = int(np.argmax(s))
            if s[g] >= p.tau:
                best = g
        if best < 0:  # start a new group
            best, ng = ng, ng + 1
        sqnorm[best] += 2 * S[i, member[best]].sum() + S[i, i]
        member[best, i] = True
        last[best] = t[i]
        labels[i] = best
    return labels


def flat(history):
    return np.arange(history.n)


def by_app(history):
    ids = {}
    return np.array([ids.setdefault(a, len(ids)) for a in history.apps])


def oracle(history, dist):
    """Whole-history agglomerative baseline; not a theoretical upper bound."""
    from sklearn.cluster import AgglomerativeClustering
    if history.n < 2:
        return np.zeros(history.n, int)
    return AgglomerativeClustering(n_clusters=None, metric="cosine", linkage="average",
                                   distance_threshold=dist).fit_predict(history.X)


def gold(history):
    return history.gold
