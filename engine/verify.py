"""Recompute saved operating points, verify exports, and write auditable results.

This does not select or change parameters. Run: python -m engine.verify
The original threshold/ablation report remains separate from this verification.
"""
import csv
import hashlib
import importlib.metadata
import json
import platform
from datetime import datetime, timezone

from . import features as F, grouping as G, metrics as M
from .evaluate import oracle_history, use
from .export import export_history


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    cfg_path = F.ROOT / 'results/config.json'
    cfg = json.loads(cfg_path.read_text())
    histories, idf = F.build()
    train = [d for d in histories if d.meta['split'] == 'train']
    held = [d for d in histories if d.meta['split'] == 'test']
    validation = [d for d in histories if d.meta['split'] == 'validation']
    if cfg.get('dataset_sha256') != digest(F.DATA / 'notifications.jsonl'):
        raise ValueError('Dataset changed since parameter selection; rerun engine.evaluate')
    if not train or not held:
        raise ValueError('Both training and test streams are required')
    results, per_history = {}, []

    def evaluate(name, preds):
        results[name] = M.score(held, preds)
        for d, pred in zip(held, preds):
            per_history.append(dict(method=name, history_id=d.meta['history_id'], **M.score([d], [pred])))

    evaluate('flat', [G.flat(d) for d in held])
    evaluate('by_app', [G.by_app(d) for d in held])
    training, validation_metrics = {}, {}
    for method, params in cfg['tuned'].items():
        use(histories, method)
        p = G.Params(**params)
        training[method] = M.score(train, [G.online(d, p) for d in train])
        validation_metrics[method] = M.score(validation, [G.online(d, p) for d in validation])
        evaluate(method, [G.online(d, p) for d in held])
    use(histories, cfg['method'])
    p = G.Params(**cfg['params'])
    evaluate('agglomerative', [oracle_history(d, p, cfg['oracle_distance']) for d in held])
    evaluate('gold', [d.gold for d in held])
    for d in histories:
        path = F.ROOT / 'prototype/data' / f'{d.meta["history_id"]}.json'
        if json.loads(path.read_text()) != export_history(d, idf, p):
            raise ValueError(f'Stale browser export: {path}; rerun python -m engine.export')
    payload = {
        'schema_version': 1,
        'verified_at_utc': datetime.now(timezone.utc).isoformat(),
        'evaluation': 'Parameters selected on validation only; features fitted on training only. Test is a fresh held-out set, authored blind to the engine after settings were frozen, evaluated once. Pairwise metrics within person streams, including across midnight. Ambiguous records masked at scoring; full-stream cards reported separately.',
        'dataset': {'total': sum(d.n for d in histories), 'train_histories': len(train), 'validation_histories': len(validation), 'validation_n': sum(d.n for d in validation),
                    'test_histories': len(held), 'train_n': sum(d.n for d in train),
                    'test_n': sum(d.n for d in held),
                    'sha256': digest(F.DATA / 'notifications.jsonl')},
        'config_sha256': digest(cfg_path),
        'configuration': cfg,
        'test_policy': cfg.get('test_policy'),
        'runtime': {'python': platform.python_version(), 'platform': platform.platform(),
                    'packages': {name: importlib.metadata.version(name) for name in ['numpy', 'scikit-learn', 'sentence-transformers']}},
        'train': training, 'validation': validation_metrics, 'test': results, 'per_history': per_history,
        'export_check': {'histories': len(histories), 'items': sum(d.n for d in histories), 'status': 'exact match'},
        'interpretation': {
            'precision': 'Synthetic test scores use hybrid-reviewed labels with author acceptance; no independent double-annotation study was performed. Consult the measured pair counts; no population guarantee.',
            'clutter': 'Card reduction is relative to the flat list. Scored-record clutter and full-stream clutter differ when ambiguous records occur. Fewer cards alone do not establish correct grouping.',
            'user_study': 'No participant study results are included.',
            'flat_precision': 'Defined as 1 when no pairs are predicted together; does not imply useful grouping.',
            'cross_app': 'Fraction of multi-item predicted groups containing two or more applications.',
            'agglomerative': 'Whole-history comparison, not a mathematical upper bound.'
        },
    }
    out = F.ROOT / 'results'
    (out / 'verified.json').write_text(json.dumps(payload, indent=2) + '\n')
    with (out / 'per_history.csv').open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(per_history[0]), lineterminator='\n')
        writer.writeheader(); writer.writerows(per_history)
    print(f'Verified {len(histories)} history exports and {sum(d.n for d in histories)} original notifications.')
    print(f'Test operating points ({sum(d.n for d in held)} notifications):')
    for name, m in results.items():
        print(f"  {name:14} P={m['precision']:.3f} R={m['recall']:.3f} F1={m['f1']:.3f} cards={m['groups']} clutter={m['clutter']:.1%}")
    print('Wrote results/verified.json and results/per_history.csv')


if __name__ == '__main__':
    main()
