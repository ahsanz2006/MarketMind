import hashlib
import re
import sqlite3
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

RULES = {
    "leadership_exit": r"\b(resign(?:s|ed|ation)?|steps? down|ousted)\b",
    "leadership_return": r"\b(reinstat(?:ed|ement)|returns? as ceo)\b",
    "earnings": r"\b(earnings|quarterly results)\b",
    "guidance": r"\b(guidance|outlook|profit warning)\b",
    "regulatory": r"\b(investigation|antitrust|export restriction|regulator)\b",
    "legal": r"\b(lawsuit|litigation|settlement)\b",
    "product": r"\b(product launch|unveils|launches)\b",
}


def canonical_url(url: str) -> str:
    parts = urlsplit(url.strip())
    if (
        parts.scheme not in ("http", "https")
        or not parts.hostname
        or parts.username
        or parts.password
    ):
        raise ValueError("Public HTTP(S) evidence URL required")
    query = [
        (k, v)
        for k, v in parse_qsl(parts.query, keep_blank_values=True)
        if not k.lower().startswith("utm_") and k.lower() not in ("fbclid", "gclid")
    ]
    return urlunsplit(
        (
            parts.scheme.lower(),
            parts.netloc.lower(),
            parts.path.rstrip("/"),
            urlencode(sorted(query)),
            "",
        )
    )


def candidates(headline: str, symbol: str) -> list[dict[str, Any]]:
    uncertain = bool(
        re.search(r"\b(rumou?r|may|might|could|reportedly|denies|not|no|didn't)\b", headline, re.I)
    )
    return [
        {
            "symbol": symbol,
            "event_type": name,
            "verification": "candidate",
            "entity_verified": False,
            "uncertain_language": uncertain,
            "evidence_excerpt": headline[:240],
            "rule_version": "1",
        }
        for name, pattern in RULES.items()
        if re.search(pattern, headline, re.I)
    ]


class FinBert:
    """Explicit, revision-pinned local CPU inference with bounded batches and persistent score cache."""

    model_name = "ProsusAI/finbert"

    def __init__(self, revision: str, cache: Path, local_only: bool = True) -> None:
        if not re.fullmatch(r"[a-f0-9]{40}", revision):
            raise ValueError("Pin FinBERT to an exact 40-character repository revision")
        self.revision = revision
        self.cache = cache
        self.local_only = local_only
        cache.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(cache) as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS scores (key TEXT PRIMARY KEY, positive REAL, negative REAL, neutral REAL)"
            )
        self._tokenizer: Any = None
        self._model: Any = None

    def _load(self) -> None:
        if self._model is not None:
            return
        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

        torch.set_num_threads(2)
        self._tokenizer = AutoTokenizer.from_pretrained(
            self.model_name,
            revision=self.revision,
            local_files_only=self.local_only,
            cache_dir=str(self.cache.parent / "huggingface"),
        )
        self._model = (
            AutoModelForSequenceClassification.from_pretrained(
                self.model_name,
                revision=self.revision,
                local_files_only=self.local_only,
                cache_dir=str(self.cache.parent / "huggingface"),
                use_safetensors=True,
            )
            .eval()
            .to("cpu")
        )

    def score(self, texts: list[str]) -> list[dict[str, float]]:
        if len(texts) > 1000 or any(len(t) > 100_000 for t in texts):
            raise ValueError("Bound sentiment requests to 1000 texts and 100000 characters each")
        results: list[dict[str, float]] = []
        with sqlite3.connect(self.cache) as db:
            for start in range(0, len(texts), 8):
                batch = texts[start : start + 8]
                keys = [
                    hashlib.sha256(f"{self.model_name}:{self.revision}:{t}".encode()).hexdigest()
                    for t in batch
                ]
                cached = [
                    db.execute(
                        "SELECT positive,negative,neutral FROM scores WHERE key=?", (k,)
                    ).fetchone()
                    for k in keys
                ]
                missing = [i for i, row in enumerate(cached) if row is None]
                if missing:
                    self._load()
                    import torch

                    tokens = self._tokenizer(
                        [batch[i] for i in missing],
                        return_tensors="pt",
                        padding=True,
                        truncation=True,
                        max_length=512,
                    )
                    with torch.inference_mode():
                        probabilities = self._model(**tokens).logits.softmax(dim=-1).cpu().numpy()
                    for i, values in zip(missing, probabilities, strict=True):
                        labels = {
                            self._model.config.id2label[j].lower(): float(v)
                            for j, v in enumerate(values)
                        }
                        row = (labels["positive"], labels["negative"], labels["neutral"])
                        cached[i] = row
                        db.execute("INSERT OR IGNORE INTO scores VALUES (?,?,?,?)", (keys[i], *row))
                for row in cached:
                    assert row is not None
                    results.append(
                        {
                            "positive": row[0],
                            "negative": row[1],
                            "neutral": row[2],
                            "sentiment": row[0] - row[1],
                        }
                    )
        return results
