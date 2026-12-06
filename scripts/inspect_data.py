"""Full, bounded-memory audit of supplied originals. Writes only derived reports/state."""

from pathlib import Path

from equity.core.config import get_settings
from equity.data.news import profile_news
from equity.data.prices import profile_prices
from equity.data.storage import atomic_json

if __name__ == "__main__":
    settings = get_settings()
    report = Path("docs/reports")
    print("Profiling every price CSV in ZIP", flush=True)
    prices = profile_prices(settings.data_dir / "raw/stock_prices/full_history.zip")
    atomic_json(report / "prices-profile.json", prices)
    print({k: v for k, v in prices.items() if k != "tickers"}, flush=True)
    print("Profiling complete news CSV using disk-backed DuckDB", flush=True)
    news = profile_news(settings.data_dir / "raw/news/All_external.csv", settings)
    atomic_json(report / "news-profile.json", news)
    print({k: v for k, v in news.items() if k != "tickers"}, flush=True)
