"""Letzte gueltige Tickerlisten je Industry/Theme/Sub-Theme.

Finviz beantwortet Screener-Abrufe mancher Actions-Runner durchgehend mit 403.
Ohne Rueckfall landeten dann leere Listen in data.json/etf_data.json. Die
Zusammensetzung der Gruppen aendert sich kaum, der letzte Stand reicht also.
Eigene Datei statt data.json, damit ein leerer Stand dort nie zur Quelle wird.
"""
import json
from pathlib import Path

PATH = Path(__file__).parent / "docs" / "data" / "ticker_lists.json"


def _load(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except Exception as e:
        print(f"  WARNING: {path.name} nicht lesbar ({e}) — wird neu aufgebaut.")
        return {}


def apply(groups: dict, path: Path = PATH) -> None:
    """Leere `tickers` in-place aus dem Cache fuellen, frische Listen merken.

    groups: {"industries"|"themes"|"subnodes": {name: {"tickers": [...], ...}}}
    """
    cache = _load(path)
    for group, rows in groups.items():
        known = cache.setdefault(group, {})
        filled = 0
        for name, row in rows.items():
            if row.get("tickers"):
                known[name] = row["tickers"]
            elif known.get(name):
                row["tickers"] = known[name]
                filled += 1
        if filled:
            print(f"  Tickerlisten {group}: {filled}/{len(rows)} aus letztem gueltigen Stand uebernommen")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(cache, ensure_ascii=False, separators=(",", ":"), sort_keys=True),
        encoding="utf-8",
    )
