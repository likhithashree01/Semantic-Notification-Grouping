"""Turn notifications into things we can compare.

For each notification we build:
  - text        "{app_type}: {title}. {body}", lower-case, OTP codes and links removed
  - embedding   numbers that capture meaning (TF-IDF, MiniLM, or mpnet)
  - keywords    important words (common/filler words removed)
  - people      sender names + chat name, and names mentioned in the text

Then, for every pair of notifications in a day, we precompute:
  S = text similarity, E = keyword overlap, P = shared person (0/1)
"""
import hashlib
import json
import math
import re
from collections import Counter
from datetime import datetime
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
CACHE = Path(__file__).resolve().parent / ".cache"

MODELS = {"minilm": "all-MiniLM-L6-v2", "mpnet": "all-mpnet-base-v2"}  # plus "tfidf"
ENT_CAP = 12.0  # sum of keyword rarity (idf) that counts as a full keyword match

# Filler words that say nothing about the topic
STOP = set("""a an the and or but if then so to of in on at by for with from up about into over after before
is are was were be been being am do does did done have has had i you he she it we they me him her us them my your
our their this that these those there here what which who whom when where why how all any some no not can could
will would should shall may might must just also too very really pls please thanks thank ty ok okay yes yeah
im it's its you're we're dont don't can't cant u ur r lol omg hi hey get got via re fwd out off one two
need want like know see let make sure still back going go come came anyone someone everyone more less""".split())
# Time words and generic words: shared by many unrelated notifications
GENERIC = set("""today tonight tomorrow tmrw tmr morning afternoon evening night week weekend day days now
am pm min mins minute minutes hour hours time reminder starting start starts soon event mtg meeting
mon tue tues wed thu thur thurs fri sat sun monday tuesday wednesday thursday friday saturday sunday
jan feb mar apr may jun jul aug sep oct nov dec update updated new due next last""".split())
# Words in sender names that are not people
SENDER_DROP = set("""the of and team staff office recruiting prof dr mr ms mrs support bot inc co llc
center dept department program chairs services service""".split())


def load_days(data_dir=None):
    """Load every day (persona, split, records) from the data folder."""
    directory = Path(data_dir) if data_dir is not None else DATA / "v1"
    if (directory / "CURRENT").exists():
        from data.pipeline.build import current_release
        directory = current_release(directory)
    meta = json.loads((directory / "days.json").read_text())
    return [{**m, "records": json.loads((directory / "days" / f"{m['day']}.json").read_text())} for m in meta]


# ---- text ----
OTP = re.compile(r"\b[a-z]?-?\d{6}\b", re.I)
URL = re.compile(r"https?://\S+|www\.\S+")


def text_of(r):
    return URL.sub(" ", OTP.sub(" ", f"{r['app_type']}: {r['title']}. {r['body']}")).lower()


def stem(w):
    """Very light stemming: 'grades' -> 'grade'."""
    w = w.removesuffix("'s")
    return w[:-1] if len(w) > 4 and w.endswith("s") and not w.endswith("ss") else w


def tokens(s):
    return re.findall(r"[a-z0-9][a-z0-9'\-]*", s.lower())


def keywords(r):
    """Important words from title + body (not the app's own name)."""
    app_words = set(tokens(r["app"]))
    out = set()
    for w in tokens(OTP.sub(" ", r["title"] + " " + r["body"])):
        w = stem(w)
        if w in STOP or w in GENERIC or w in app_words:
            continue
        if w.isdigit() and len(w) < 3:  # skip small numbers like times and prices
            continue
        if len(w) < 3:
            continue
        out.add(w)
    return out


def people(r):
    """Return (senders, mentions). Senders = name words + chat name. Mentions = names in the text."""
    senders = {w for w in re.findall(r"[a-z]+", r["sender"].lower()) if w not in SENDER_DROP and len(w) >= 3}
    if r["app_type"] in ("chat", "sms") and r["title"]:
        senders.add("chat:" + r["title"].lower())  # same chat / channel
    text = r["title"] + " " + r["body"]
    mentions = {w.lower() for w in re.findall(r"\b[A-Z][a-z]{2,}\b", text)}
    mentions |= set(re.findall(r"@([a-z0-9_.]+)", text.lower()))
    return senders, mentions - STOP - GENERIC


class Idf:
    """How rare a word is in the TRAINING notifications (rare = more informative)."""

    def __init__(self, kw_sets):
        self.n = len(kw_sets)
        self.df = Counter(w for k in kw_sets for w in k)

    def __call__(self, w):
        return math.log((self.n + 1) / (self.df.get(w, 0) + 1)) + 1


# ---- embeddings ----
def embed_all(days, method):
    """Return one embedding matrix per day (rows are unit length). Cached on disk."""
    if method not in {"tfidf", *MODELS}:
        raise ValueError(f"Unknown embedding method: {method}")
    texts = [text_of(r) for d in days for r in d["records"]]
    # TF-IDF depends on which records are training data, not just their text.
    identity = method + "\n".join(texts)
    if method == "tfidf":
        identity += json.dumps([(d["day"], d["split"], len(d["records"])) for d in days])
    key = hashlib.md5(identity.encode()).hexdigest()[:12]
    f = CACHE / f"{method}-{key}.npy"
    if f.exists():
        X = np.load(f, allow_pickle=False)
        if X.ndim != 2 or len(X) != len(texts) or not np.isfinite(X).all():
            raise ValueError(f"Invalid embedding cache: {f}. Remove it and rerun.")
    else:
        if method == "tfidf":
            from sklearn.feature_extraction.text import TfidfVectorizer
            train = [text_of(r) for d in days if d["split"] == "train" for r in d["records"]]
            vec = TfidfVectorizer(sublinear_tf=True, stop_words="english").fit(train)  # fit on train only
            X = vec.transform(texts).toarray().astype(np.float32)
        else:
            from sentence_transformers import SentenceTransformer
            model = SentenceTransformer(MODELS[method], device="cpu")
            X = model.encode(texts, batch_size=64, normalize_embeddings=True).astype(np.float32)
        CACHE.mkdir(exist_ok=True)
        np.save(f, X)
    out, i = [], 0
    for d in days:
        out.append(X[i:i + len(d["records"])])
        i += len(d["records"])
    return out


# ---- per-day features ----
class Day:
    """One day, with everything the grouper needs precomputed."""

    def __init__(self, d, idf):
        self.meta = d
        self.records = recs = d["records"]
        n = len(recs)
        self.n = n
        times = [datetime.fromisoformat(r["timestamp"]) for r in recs]
        if times != sorted(times):
            raise ValueError("Notifications must be ordered by timestamp")
        self.t = np.array([(t - times[0]).total_seconds() / 3600 for t in times])
        self.kw = [keywords(r) for r in recs]
        self.ppl = [people(r) for r in recs]
        # gold labels: same number = same topic; every "none" item gets its own number
        names = {}
        self.scorable = np.array([r.get("label_status") != "ambiguous" for r in recs], dtype=bool)
        self.gold = np.array([names.setdefault(r["gold_group"], len(names)) if r["gold_group"] not in ("none", None) else -1 - i
                              for i, r in enumerate(recs)], dtype=int)
        self.apps = [r["app"] for r in recs]
        # E = keyword overlap (0..1), P = shared person (0/1)
        self.E = np.zeros((n, n), np.float32)
        self.P = np.zeros((n, n), np.float32)
        for i in range(n):
            for j in range(i):
                shared = self.kw[i] & self.kw[j]
                if shared:
                    self.E[i, j] = self.E[j, i] = min(1.0, sum(idf(w) for w in sorted(shared)) / ENT_CAP)
                (si, mi), (sj, mj) = self.ppl[i], self.ppl[j]
                if (si & sj) or (si & mj) or (mi & sj):
                    self.P[i, j] = self.P[j, i] = 1.0
        self.S = None  # text similarity; set per embedding method

    def set_embedding(self, X):
        if X.ndim != 2 or len(X) != self.n or not np.isfinite(X).all():
            raise ValueError("Provide a finite embedding matrix with one row per notification")
        self.X = X
        self.S = (X @ X.T).astype(np.float32)


def build(days=None):
    """Load data and return (list of Day, Idf)."""
    days = load_days() if days is None else days
    idf = Idf([keywords(r) for d in days if d["split"] == "train" for r in d["records"]])
    return [Day(d, idf) for d in days], idf
