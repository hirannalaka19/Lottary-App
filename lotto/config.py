"""Load and validate config.yaml."""
from __future__ import annotations

from pathlib import Path

import yaml

from .paths import CONFIG_FILE, ROOT


class Config:
    def __init__(self, data: dict, path: Path):
        self.path = path
        self._d = data
        self.sheet_code: str = data.get("sheet_code", "SK")
        self.output_dir: Path = ROOT / data.get("output_dir", "out")
        self.timezone: str = data.get("timezone", "Asia/Colombo")
        self.retry: dict = data.get("retry", {}) or {}
        self.layout: dict = data.get("layout", {}) or {}
        self.updates: dict = data.get("updates", {}) or {}
        self.lotteries: list[dict] = data.get("lotteries", []) or []
        self._check()

    def _check(self) -> None:
        if not self.lotteries:
            raise ValueError(f"{self.path}: no lotteries configured")
        seen = set()
        for lot in self.lotteries:
            for req in ("key", "source", "match", "name_si"):
                if not lot.get(req):
                    raise ValueError(f"{self.path}: lottery entry missing '{req}': {lot}")
            if lot["source"] not in ("NLB", "DLB"):
                raise ValueError(f"{self.path}: {lot['key']} has bad source {lot['source']!r}")
            if lot["key"] in seen:
                raise ValueError(f"{self.path}: duplicate lottery key {lot['key']!r}")
            seen.add(lot["key"])

    def by_source(self, source: str) -> list[dict]:
        return [l for l in self.lotteries if l["source"] == source]

    def lay(self, name: str, default):
        return self.layout.get(name, default)


def load(path: Path | str | None = None) -> Config:
    p = Path(path) if path else CONFIG_FILE
    if not p.exists():
        raise FileNotFoundError(f"Configuration file not found: {p}")
    with p.open("r", encoding="utf-8") as fh:
        return Config(yaml.safe_load(fh) or {}, p)
