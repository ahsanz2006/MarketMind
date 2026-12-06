"""Synthetic numerical smoke checks, not financial-performance validation."""

import importlib.util

import numpy as np
import pytest

from equity.ml.training import estimator, positive_probability


@pytest.mark.parametrize("engine", ["xgboost", "lightgbm"])
def test_optional_boosting(engine):
    if importlib.util.find_spec(engine) is None:
        pytest.skip(f"{engine} optional dependency not installed")
    rng = np.random.default_rng(42)
    x = rng.normal(size=(100, 4))
    y = (x[:, 0] > 0).astype(int)
    classifier = estimator(engine, True)
    classifier.fit(x, y)
    assert np.isfinite(positive_probability(classifier, x)).all()
    regressor = estimator(engine)
    regressor.fit(x, x[:, 0])
    assert np.isfinite(regressor.predict(x)).all()
