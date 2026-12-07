"""Grouping methods.

online() is our system. It reads notifications in time order. For each one it scores
every open group and joins the best one if the score is at least tau; otherwise it
starts a new group.

  score = alpha * text similarity (group average, or best member if link="max")
        + beta  * keyword overlap with a group member
        + gamma * shared person with a group member
        - delta * time since the group's last item (0..1, full after 6 hours)
        + reference_bonus if both mention the same order/booking/HW number

A group closes after close_h hours with nothing new. With safeguards on, a message
is kept alone if its text is hidden or empty, and it cannot join a group whose
reference number conflicts with its own.

Baselines: flat (no grouping) and by_app (one stack per app).
"""

from dataclasses import asdict, dataclass

import numpy as np


@dataclass(frozen=True)
class Params:
    tau: float = 0.5  # threshold to join a group
    alpha: float = 1.0  # text similarity weight
    beta: float = 0.0  # keyword weight
    gamma: float = 0.0  # people weight
    delta: float = 0.0  # time-gap penalty weight
    close_h: float = 6.0  # hours of silence before a group closes
    link: str = "avg"  # "avg": compare with the group average; "max": with the best-matching member

    safeguards: bool = False  # content and reference-number checks
    reference_bonus: float = 0.5  # added when the group shares a reference number
    min_text: float = 0.25  # minimum text similarity unless a reference matches

    def __post_init__(self):
        if self.link not in ("avg", "max"):
            raise ValueError("link must be avg or max")
        if not all(
            np.isfinite(v)
            for v in (
                self.tau,
                self.alpha,
                self.beta,
                self.gamma,
                self.delta,
                self.close_h,
                self.reference_bonus,
                self.min_text,
            )
        ):
            raise ValueError("Grouping parameters must be finite")
        if type(self.safeguards) is not bool or not 0 <= self.min_text <= 1 or self.reference_bonus < 0:
            raise ValueError("Invalid content/reference safeguards")
        if self.close_h < 0 or min(self.alpha, self.beta, self.gamma, self.delta) < 0:
            raise ValueError("Weights and group lifetime must be nonnegative")

    def as_dict(self):
        return asdict(self)


def candidate_scores(history, i, membership, sqnorm, last, p):
    """Score notification i against each group (one row of membership per group).

    Also used by export.py, so the "why grouped?" score matches the real decision.
    """
    S, E, P = history.S, history.E, history.P
    gap = history.t[i] - last
    if p.link == "avg":
        cosine = (membership @ S[i]) / np.sqrt(np.maximum(sqnorm, 1e-9))
        scores = p.alpha * cosine
        if p.beta:
            scores += p.beta * np.where(membership, E[i], 0).max(1)
        if p.gamma:
            scores += p.gamma * np.where(membership, P[i], 0).max(1)
    else:
        pair = p.alpha * S[i] + p.beta * E[i] + p.gamma * P[i]
        scores = np.where(membership, pair, -np.inf).max(1)
    scores = scores - p.delta * np.minimum(gap / 6, 1)
    allowed = gap <= p.close_h
    if p.safeguards:
        shared = (membership & history.R[i]).any(1)
        conflicts = (membership & history.C[i]).any(1)
        text_support = np.where(membership, S[i], -np.inf).max(1)
        allowed &= history.groupable[i] & ~conflicts
        allowed &= (membership & history.groupable).any(1)
        allowed &= shared | (text_support >= p.min_text)
        scores += p.reference_bonus * shared
    return np.where(allowed, scores, -np.inf)


def score_members(history, i, members, p):
    """Score notification i against one group of earlier notifications."""
    if not members or any(j < 0 or j >= i for j in members):
        raise ValueError("A join requires earlier notification indices")
    membership = np.zeros((1, history.n), dtype=bool)
    membership[0, members] = True
    sqnorm = np.array([history.S[np.ix_(members, members)].sum()])
    last = np.array([history.t[max(members)]])
    return float(candidate_scores(history, i, membership, sqnorm, last, p)[0])


def online(history, p):
    """Group notifications one at a time, using only earlier ones. Returns a group id per item."""
    n = history.n
    if n and history.S is None:
        raise ValueError("Set notification embeddings before grouping")
    member = np.zeros((n, n), dtype=bool)
    sqnorm = np.zeros(n)
    last = np.zeros(n)
    labels = np.empty(n, dtype=int)
    ng = 0
    for i in range(n):
        best = -1
        if ng:
            scores = candidate_scores(history, i, member[:ng], sqnorm[:ng], last[:ng], p)
            g = int(np.argmax(scores))
            if scores[g] >= p.tau:
                best = g
        if best < 0:
            best, ng = ng, ng + 1
        sqnorm[best] += 2 * history.S[i, member[best]].sum() + history.S[i, i]
        member[best, i] = True
        last[best] = history.t[i]
        labels[i] = best
    return labels


def flat(history):
    return np.arange(history.n)


def by_app(history):
    ids = {}
    return np.array([ids.setdefault(a, len(ids)) for a in history.apps])
