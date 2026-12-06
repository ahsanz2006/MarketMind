"""Cached-weight inference contract only. Synthetic text; no sentiment-accuracy or return claim."""

import importlib.util

import pytest

from equity.core.config import get_settings
from equity.ml.news import FinBert

pytestmark = pytest.mark.nlp


def test_cached_finbert_probabilities_and_replay():
    settings = get_settings()
    revision = settings.finbert_revision
    weight = (
        settings.state_dir
        / "huggingface/models--ProsusAI--finbert/snapshots"
        / revision
        / "model.safetensors"
    )
    if importlib.util.find_spec("torch") is None or not weight.exists():
        pytest.skip("Cached optional FinBERT runtime/weights not available")
    scorer = FinBert(revision, settings.state_dir / "test-sentiment-cache.sqlite", local_only=True)
    texts = [
        "Synthetic company reports increased profits.",
        "Synthetic company reports a net loss.",
    ]
    values = scorer.score(texts)
    for row in values:
        assert sum(row[k] for k in ("positive", "negative", "neutral")) == pytest.approx(
            1, abs=1e-6
        )
        assert -1 <= row["sentiment"] <= 1
    assert scorer.score(texts) == values
