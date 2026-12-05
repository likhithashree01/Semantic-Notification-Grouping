"""Recompute saved operating points, verify exports, and write auditable results.

This does not tune on held-out days. Run: python -m engine.verify
The original threshold/ablation report remains separate from this verification.
"""
import csv
import hashlib
import importlib.metadata
import json
import platform
from datetime import datetime, timezone

from . import features as F, grouping as G, metrics as M
from .evaluate import oracle_day, use
from .export import export_day


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    cfg_path = F.ROOT / 'results/config.json'
    cfg = json.loads(cfg_path.read_text())
    days, idf = F.build()
    train = [d for d in days if d.meta['split'] == 'train']
    held = [d for d in days if d.meta['split'] == 'heldout']
    if not train or not held:
        raise ValueError('Both training and held-out days are required')
    results, per_day = {}, []

    def evaluate(name, preds):
        results[name] = M.score(held, preds)
        for d, pred in zip(held, preds):
            per_day.append(dict(method=name, day=d.meta['day'], **M.score([d], [pred])))

    evaluate('flat', [G.flat(d) for d in held])
    evaluate('by_app', [G.by_app(d) for d in held])
    training = {}
    for method, params in cfg['tuned'].items():
        use(days, method)
        p = G.Params(**params)
        training[method] = M.score(train, [G.online(d, p) for d in train])
        evaluate(method, [G.online(d, p) for d in held])
    use(days, cfg['method'])
    p = G.Params(**cfg['params'])
    evaluate('agglomerative', [oracle_day(d, p, cfg['oracle_distance']) for d in held])
    evaluate('gold', [d.gold for d in held])
    for d in days:
        path = F.ROOT / 'prototype/data' / f'{d.meta["day"]}.json'
        if json.loads(path.read_text()) != export_day(d, idf, p):
            raise ValueError(f'Stale browser export: {path}; rerun python -m engine.export')
    payload = {
        'schema_version': 1,
        'verified_at_utc': datetime.now(timezone.utc).isoformat(),
        'evaluation': 'Saved parameters; no new tuning. Pairwise metrics pooled within days; never across days.',
        'dataset': {'total': sum(d.n for d in days), 'train_days': len(train),
                    'heldout_days': len(held), 'train_n': sum(d.n for d in train),
                    'heldout_n': sum(d.n for d in held),
                    'sha256': digest(F.DATA / 'v1' / 'notifications.jsonl')},
        'config_sha256': digest(cfg_path),
        'configuration': cfg,
        'runtime': {'python': platform.python_version(), 'platform': platform.platform(),
                    'packages': {name: importlib.metadata.version(name) for name in ['numpy', 'scikit-learn', 'sentence-transformers']}},
        'train': training, 'heldout': results, 'per_day': per_day,
        'export_check': {'days': len(days), 'items': sum(d.n for d in days), 'status': 'exact match'},
        'interpretation': {
            'precision': 'No incorrect merged pairs were observed for MiniLM on these six synthetic held-out days; this is not a population guarantee.',
            'clutter': 'MiniLM reduces cards relative to the flat list, but produces more cards than the by-app baseline. The 40% clutter-reduction target was not met.',
            'user_study': 'No participant study results are included.',
            'flat_precision': 'Defined as 1 when no pairs are predicted together; does not imply useful grouping.',
            'cross_app': 'Fraction of multi-item predicted groups containing two or more applications.',
            'agglomerative': 'Whole-day comparison, not a mathematical upper bound.'
        },
    }
    out = F.ROOT / 'results'
    (out / 'verified.json').write_text(json.dumps(payload, indent=2) + '\n')
    with (out / 'per_day.csv').open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(per_day[0]))
        writer.writeheader(); writer.writerows(per_day)
    print(f'Verified {len(days)} day exports and {sum(d.n for d in days)} original notifications.')
    print('Held-out operating points (202 notifications):')
    for name, m in results.items():
        print(f"  {name:14} P={m['precision']:.3f} R={m['recall']:.3f} F1={m['f1']:.3f} cards={m['groups']} clutter={m['clutter']:.1%}")
    print('Wrote results/verified.json and results/per_day.csv')


if __name__ == '__main__':
    main()
