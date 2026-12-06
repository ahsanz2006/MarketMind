"""Deterministic candidate intelligence. No claim of event truth, return probability or calibrated severity."""

import hashlib
import re
from collections import defaultdict
from datetime import timedelta
from typing import Any
from urllib.parse import urlsplit

import polars as pl

ALIASES = {
    "AAPL": ["apple"],
    "MSFT": ["microsoft"],
    "NVDA": ["nvidia"],
    "AMZN": ["amazon"],
    "GOOGL": ["alphabet", "google"],
    "META": ["meta platforms", "facebook"],
    "JPM": ["jpmorgan", "jp morgan"],
    "V": ["visa"],
    "WMT": ["walmart"],
    "JNJ": ["johnson & johnson"],
    "PG": ["procter & gamble"],
    "KO": ["coca-cola", "coca cola"],
    "PEP": ["pepsico"],
    "COST": ["costco"],
    "HD": ["home depot"],
    "UNH": ["unitedhealth"],
    "XOM": ["exxon"],
    "CVX": ["chevron"],
    "IBM": ["ibm", "international business machines"],
    "CSCO": ["cisco"],
}
EVENT_RULES = {
    "ceo_resignation": r"\b(ceo|chief executive).{0,50}\b(resign|step.? down|ousted)",
    "ceo_appointment": r"\b(appoint|nam(?:e|es|ed)|new).{0,40}\b(ceo|chief executive)",
    "leadership_change": r"\b(executive|chairman|cfo|chief financial).{0,40}\b(appoint|resign|retir|depart)",
    "earnings_announcement": r"\b(earnings|quarterly results|financial results)\b",
    "earnings_surprise": r"\b(earnings|eps).{0,30}\b(beat|miss|surprise)",
    "guidance_increase": r"\b(rais|boost|increas|lift)\w*.{0,25}\b(guidance|outlook|forecast)",
    "guidance_reduction": r"\b(cut|lower|reduc|withdraw)\w*.{0,25}\b(guidance|outlook|forecast)",
    "product_launch": r"\b(launch|unveil|introduc)\w*.{0,30}\b(product|service|chip|iphone|platform)",
    "commercial_contract": r"\b(contract|commercial agreement|supply agreement)\b",
    "acquisition": r"\b(acquir|acquisition|buyout|takeover)\w*",
    "merger": r"\b(merger|merge|combination)\b",
    "restructuring": r"\b(restructur|reorganiz|spin.?off)\w*",
    "layoffs": r"\b(layoff|lay.?off|job cuts|cut.{0,15}jobs)\w*",
    "regulatory_investigation": r"\b(antitrust|regulator|investigation|probe)\b",
    "lawsuit": r"\b(lawsuit|litigation|sued|court ruling|settlement)\b",
    "export_restriction": r"\b(export.{0,20}(ban|restrict|control))",
    "cybersecurity": r"\b(cyberattack|cybersecurity|data breach|ransomware|hacked)\b",
    "dividend_increase": r"\b(rais|increas|boost)\w*.{0,20}\bdividend",
    "dividend_reduction": r"\b(cut|reduc|suspend)\w*.{0,20}\bdividend",
    "buyback": r"\b(buyback|share repurchase|stock repurchase)\b",
    "credit_rating": r"\b(credit rating|downgrad|upgrad)\w*",
    "bankruptcy": r"\b(bankrupt|chapter 11|insolvency|default)\w*",
    "operational_disruption": r"\b(outage|plant closure|production halt|supply disruption|recall)\b",
}
STOP = {
    "the",
    "a",
    "an",
    "and",
    "or",
    "of",
    "to",
    "for",
    "in",
    "on",
    "as",
    "is",
    "at",
    "with",
    "by",
    "from",
    "its",
    "after",
    "says",
    "said",
}


def entities(headline: str, associated: str) -> list[str]:
    found = {associated}
    for symbol, names in ALIASES.items():
        if any(
            re.search(r"\b" + re.escape(name) + r"\b", headline, re.I) for name in names
        ) or re.search(r"(?:\$|NYSE:|NASDAQ:)" + re.escape(symbol) + r"\b", headline):
            found.add(symbol)
    return sorted(found)


def source_category(url: str) -> str:
    host = (urlsplit(url).hostname or "").lower()
    if host in ("sec.gov", "www.sec.gov", "data.sec.gov"):
        return "official_sec_domain"
    if host in (
        "reuters.com",
        "www.reuters.com",
        "bloomberg.com",
        "www.bloomberg.com",
        "apnews.com",
        "www.wsj.com",
    ):
        return "established_media_report_not_independently_verified"
    return "unverified_source"


def event_candidates(headline: str, symbol: str) -> list[dict[str, Any]]:
    uncertain = bool(
        re.search(r"\b(rumou?r|may|might|could|reportedly|denies|not|no|didn.t)\b", headline, re.I)
    )
    associated = entities(headline, symbol)
    return [
        {
            "event_type": name,
            "companies": associated,
            "verification": "candidate",
            "entity_verified": False,
            "uncertain_language": uncertain,
            "severity": None,
            "review_priority": "high"
            if name in ("bankruptcy", "cybersecurity", "operational_disruption", "ceo_resignation")
            else "normal",
            "priority_basis": "unvalidated_rule_only",
            "event_at": None,
            "impact_horizon": None,
            "evidence_excerpt": headline[:240],
            "rule_version": "events-v2",
        }
        for name, pattern in EVENT_RULES.items()
        if re.search(pattern, headline, re.I)
    ]


def cluster_news(frame: pl.DataFrame) -> pl.DataFrame:
    """Online lexical clusters: future arrivals never union existing past clusters.

    Jaccard >= .85 within 48 availability-hours. This is a dedupe candidate rule, not semantic truth.
    """
    rows = []
    history: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in frame.sort("available_at", "article_id").iter_rows(named=True):
        symbol = row["symbol"]
        tokens = set(re.findall(r"[a-z0-9]+", row["headline"].lower())) - STOP
        recent = [
            past
            for past in history[symbol]
            if row["available_at"] - past["available_at"] <= timedelta(hours=48)
        ]
        cluster = hashlib.sha256(f"{symbol}|{row['article_id']}".encode()).hexdigest()
        duplicate = False
        for past in recent:
            union = tokens | past["tokens"]
            if tokens and union and len(tokens & past["tokens"]) / len(union) >= 0.85:
                cluster = past["cluster"]
                duplicate = True
                break
        history[symbol] = [
            *recent,
            {"available_at": row["available_at"], "tokens": tokens, "cluster": cluster},
        ]
        rows.append(
            {
                "article_id": row["article_id"],
                "symbol": symbol,
                "intelligence_cluster_id": cluster,
                "near_duplicate": duplicate,
                "associated_companies": entities(row["headline"], symbol),
                "source_category": source_category(row["url"]),
                "intelligence_source_host": urlsplit(row["url"]).hostname,
                "relevance_basis": "explicit_company_mention"
                if any(
                    re.search(r"\b" + re.escape(name) + r"\b", row["headline"], re.I)
                    for name in ALIASES.get(symbol, [])
                )
                else "provider_association_only",
            }
        )
    return frame.join(pl.DataFrame(rows), on=["article_id", "symbol"], how="left", validate="1:1")


def news_features(
    panel: pl.DataFrame, news: pl.DataFrame, retrospective: bool = False
) -> pl.DataFrame:
    if not retrospective and (
        news.filter(~pl.col("sentiment_vintage_verified").fill_null(False)).height
        or news["sentiment_model_available_at"].null_count()
    ):
        raise ValueError(
            "Historical NLP vintage is not verified; use explicitly retrospective research only"
        )
    records = []
    for row in panel.select("symbol", "session", "cutoff_at").iter_rows(named=True):
        source = news.filter(pl.col("symbol") == row["symbol"])
        eligible = source.filter(pl.col("available_at") < row["cutoff_at"])
        if not retrospective:
            eligible = eligible.filter(pl.col("sentiment_model_available_at") < row["cutoff_at"])
        record = {"symbol": row["symbol"], "session": row["session"]}
        for days in (1, 7, 21):
            window = eligible.filter(
                pl.col("available_at") >= row["cutoff_at"] - timedelta(days=days)
            ).unique("intelligence_cluster_id")
            record.update(
                {
                    f"news_count_{days}d": float(window.height) if window.height else None,
                    f"news_sentiment_{days}d": float(window["sentiment"].to_numpy().mean())
                    if window.height
                    else None,
                    f"news_negative_{days}d": float((window["negative"] > 0.5).to_numpy().mean())
                    if window.height
                    else None,
                    f"news_sources_{days}d": float(
                        window["url"]
                        .map_elements(lambda url: urlsplit(url).hostname, return_dtype=pl.String)
                        .n_unique()
                    )
                    if window.height
                    else None,
                }
            )
        a, b = record["news_sentiment_1d"], record["news_sentiment_7d"]
        record["sentiment_acceleration"] = a - b if a is not None and b is not None else None
        a, b = record["news_count_1d"], record["news_count_21d"]
        record["news_volume_ratio"] = (
            a / (b / 21) if a is not None and b is not None and b > 0 else None
        )
        records.append(record)
    columns = [
        "news_count_1d",
        "news_sentiment_1d",
        "news_negative_1d",
        "news_sources_1d",
        "news_count_7d",
        "news_sentiment_7d",
        "news_negative_7d",
        "news_sources_7d",
        "news_count_21d",
        "news_sentiment_21d",
        "news_negative_21d",
        "news_sources_21d",
        "sentiment_acceleration",
        "news_volume_ratio",
    ]
    features = pl.DataFrame(records, schema_overrides={name: pl.Float64 for name in columns})
    return panel.join(features, on=["symbol", "session"], how="left").with_columns(
        pl.lit(retrospective).alias("retrospective_nlp")
    )
