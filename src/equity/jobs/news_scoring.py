import hashlib
import json
from datetime import UTC, datetime
from typing import Any

import polars as pl
import pyarrow.parquet as pq

from equity.core.config import Settings
from equity.data.storage import SnapshotStore
from equity.ml.news import FinBert, candidates


def score_news(
    settings: Settings, allow_download: bool = False, max_articles: int | None = None
) -> dict[str, Any]:
    store = SnapshotStore(settings.data_dir / "curated")
    source = store.current("news", verify=True)
    scorer = FinBert(
        settings.finbert_revision,
        settings.state_dir / "sentiment-cache.sqlite",
        local_only=not allow_download,
    )
    metadata: dict[str, Any] = {
        "source_snapshot": source.name,
        "model": scorer.model_name,
        "revision": scorer.revision,
        "weights_sha256": scorer.expected_sha256,
        "tokenizer_revision": scorer.revision,
        "inference_configuration": {
            "device": "cpu",
            "batch_size": 8,
            "max_length": 512,
            "truncation": True,
            "safetensors_only": True,
        },
        "processing_started_at": datetime.now(UTC),
        "scored": 0,
        "max_articles": max_articles,
        "partial": max_articles is not None,
        "events_verification": "candidate only",
        "sentiment_model_available_at": settings.finbert_available_at,
        "historical_model_vintage_verified": settings.finbert_available_at is not None
        and bool(settings.finbert_vintage_evidence),
        "model_vintage_evidence": settings.finbert_vintage_evidence,
    }
    with store.writer("scored_news", metadata) as stage:
        index = 0
        for file in sorted(source.rglob("*.parquet")):
            for batch in pq.ParquetFile(file).iter_batches(batch_size=128):
                frame = pl.from_arrow(batch)
                assert isinstance(frame, pl.DataFrame)
                if max_articles is not None:
                    frame = frame.head(max_articles - metadata["scored"])
                if frame.is_empty():
                    break
                scores = scorer.score(frame["headline"].to_list())
                events = [
                    json.dumps(candidates(row["headline"], row["symbol"]))
                    for row in frame.iter_rows(named=True)
                ]
                output = frame.hstack(pl.DataFrame(scores)).with_columns(
                    pl.Series("event_candidates", events),
                    pl.Series(
                        "source_text_sha256",
                        [
                            hashlib.sha256(text.encode()).hexdigest()
                            for text in frame["headline"].to_list()
                        ],
                    ),
                    pl.lit(datetime.now(UTC)).alias("processed_at"),
                    pl.lit(scorer.revision).alias("sentiment_revision"),
                    pl.lit(settings.finbert_available_at, dtype=pl.Datetime("us", "UTC")).alias(
                        "sentiment_model_available_at"
                    ),
                    pl.lit(metadata["historical_model_vintage_verified"]).alias(
                        "sentiment_vintage_verified"
                    ),
                )
                output.write_parquet(stage / f"part-{index:06d}.parquet", compression="zstd")
                metadata["scored"] += frame.height
                index += 1
                if max_articles is not None and metadata["scored"] >= max_articles:
                    break
            if max_articles is not None and metadata["scored"] >= max_articles:
                break
    return metadata
