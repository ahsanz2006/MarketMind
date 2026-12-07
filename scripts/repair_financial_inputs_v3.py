from pathlib import Path

from equity.core.config import Settings
from equity.core.resources import heavy_work
from equity.data.storage import atomic_json
from equity.jobs.financial_inputs import normalize_cached_financials


@heavy_work
def main() -> None:
    report = normalize_cached_financials(Settings())
    atomic_json(Path("docs/reports/financial-input-repair-v3.json"), report)
    print({"companies": len(report["companies"]), "frozen_v2_modified": False})


if __name__ == "__main__":
    main()
