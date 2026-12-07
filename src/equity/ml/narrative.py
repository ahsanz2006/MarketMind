"""Evidence spans and semantic distinctions; official hosting does not make a classifier ground truth."""

import hashlib
import re
from typing import Any

PATTERNS = {
    "executive_departure": r"(?:chief executive|chief financial|\bceo\b|\bcfo\b|\bpresident\b).{0,180}(?:resign\w*|step\w* down|retir\w*)|(?:resign\w*|stepp?\w* down).{0,180}(?:chief executive|chief financial|\bceo\b|\bcfo\b)",
    "executive_appointment": r"(?:appoint\w*|will become|named).{0,150}(?:chief executive|chief financial|\bceo\b|\bcfo\b)|(?:chief executive|chief financial|\bceo\b|\bcfo\b).{0,150}(?:appoint\w*|will become)",
    "earnings_surprise": r"(?:earnings|eps).{0,100}(?:beat|miss|exceed)\w*.{0,80}(?:consensus|analyst.{0,20}estimat)|(?:consensus|analyst.{0,20}estimat).{0,100}(?:beat|miss)\w*",
    "guidance_increase": r"(?:rais|increas|boost)\w*.{0,80}(?:guidance|outlook)",
    "guidance_reduction": r"(?:lower|reduc|cut)\w*.{0,80}(?:guidance|outlook)",
    "guidance_withdrawal": r"(?:suspend|withdraw)\w*.{0,80}(?:guidance|outlook)",
    "regulatory_investigation": r"(?:sec|ftc|justice department|regulator\w*).{0,180}(?:investigat\w*|probe)|(?:investigat\w*|probe).{0,180}(?:sec\b|ftc\b|justice department|regulator)",
    "lawsuit": r"(?:filed|files|filing|brought|sues|sued).{0,100}(?:lawsuit|complaint|civil action)|(?:lawsuit|complaint).{0,100}(?:filed|brought)",
    "acquisition": r"(?:agreement to acquire|agreed to acquire|completed.{0,50}acquisition|acquired)",
    "product_announcement": r"(?:introduc|launch|unveil|announc)\w*.{0,100}(?:platform|chip|iphone|product|service)",
    "financial_deterioration": r"(?:net loss|loss increased|revenue declined|revenue decreased|profit declined|profits fell|medical.{0,80}higher than anticipated)",
}


def classify_document(
    text: str, symbol: str, source_url: str, source_sha256: str
) -> list[dict[str, Any]]:
    result = []
    normalized = re.sub(r"\s+", " ", text)
    for label, pattern in PATTERNS.items():
        matches = list(re.finditer(pattern, normalized, re.I))
        if not matches:
            continue
        match = matches[0]
        start, end = max(0, match.start() - 80), min(len(normalized), match.end() + 80)
        sentence = normalized[start:end]
        uncertain = bool(re.search(r"\b(not|denies|rumou?r|may|might|could|if)\b", sentence, re.I))
        stage = "announcement"
        if label == "acquisition":
            stage = (
                "proposed" if re.search(r"agreement|agreed", match.group(), re.I) else "completed"
            )
        result.append(
            {
                "candidate_id": hashlib.sha256(
                    f"{symbol}|{source_sha256}|{label}|{start}".encode()
                ).hexdigest(),
                "symbol": symbol,
                "event_type": label,
                "stage": stage,
                "source_url": source_url,
                "source_sha256": source_sha256,
                "evidence_start": start,
                "evidence_end": end,
                "evidence_excerpt": " ".join(sentence.split()[:25]),
                "uncertain_language": uncertain,
                "verification": "official_source_text_candidate",
                "narrative_human_reviewed": False,
                "severity": None,
                "model_version": "narrative-rules-v3",
            }
        )
    return result


def reviewed_accuracy(corpus: list[dict[str, Any]], minimum: int = 30) -> dict[str, Any]:
    reviewed = [
        row
        for row in corpus
        if row.get("human_reviewed") is True
        and row.get("reviewer")
        and row.get("source_sha256")
        and row.get("labels") is not None
    ]
    reviewed = list({row["source_sha256"]: row for row in reviewed}.values())
    if len(reviewed) < minimum:
        return {
            "available": False,
            "reviewed_documents": len(reviewed),
            "minimum": minimum,
            "accuracy": None,
            "reason": "Independent human ground truth insufficient; source candidates are not labels",
        }
    from sklearn.metrics import precision_recall_fscore_support

    labels = sorted(
        set(label for row in reviewed for label in [*row["labels"], *row["predicted_labels"]])
    )
    truth = [[int(label in row["labels"]) for label in labels] for row in reviewed]
    prediction = [[int(label in row["predicted_labels"]) for label in labels] for row in reviewed]
    precision, recall, f1, _ = precision_recall_fscore_support(
        truth, prediction, average="micro", zero_division=0
    )
    return {
        "available": True,
        "documents": len(reviewed),
        "micro_precision": float(precision),
        "micro_recall": float(recall),
        "micro_f1": float(f1),
        "limitations": "Reviewed convenience sample; selection bias and per-class small sample limits remain",
    }
