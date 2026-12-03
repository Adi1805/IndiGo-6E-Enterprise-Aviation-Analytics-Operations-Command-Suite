"""Local trusted artifacts; no training in HTTP requests."""
from pathlib import Path
import os
import tempfile
import joblib
import numpy as np
import pandas as pd
import sklearn
from functools import lru_cache

ROOT = Path(__file__).resolve().parent
ARTIFACT = ROOT / 'catering_models' / 'full_history_v1.joblib'
REVISION = 'full-history-rf-v1'

def fingerprint(source):
    s = Path(source).stat()
    return {'source_size': s.st_size, 'source_mtime_ns': s.st_mtime_ns,
            'revision': REVISION, 'sklearn': sklearn.__version__,
            'numpy': np.__version__, 'pandas': pd.__version__, 'joblib': joblib.__version__}

def save_bundle(source, bundle, expected):
    if fingerprint(source) != expected:
        raise RuntimeError('Source or runtime changed during training; no model saved.')
    ARTIFACT.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix='training_', suffix='.tmp', dir=ARTIFACT.parent)
    os.close(fd)
    try:
        joblib.dump({'fingerprint': expected, **bundle}, name, compress=3)
        os.replace(name, ARTIFACT)
    finally:
        if os.path.exists(name): os.unlink(name)

def load_bundle(source):
    if not ARTIFACT.is_file():
        raise ValueError('Full-history model not installed. Stop dashboard and run python -u train_catering_full_history.py.')
    current = fingerprint(source)
    s = ARTIFACT.stat()
    return _load(tuple(sorted(current.items())), s.st_size, s.st_mtime_ns)

@lru_cache(maxsize=1)
def _load(signature, size, mtime):
    # Load only artifacts generated locally by the supplied trainer.
    bundle = joblib.load(ARTIFACT)
    if bundle.get('fingerprint') != dict(signature):
        raise ValueError('Saved model does not match current source or package versions. Retrain offline.')
    return bundle
