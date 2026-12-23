"""Loader and query interface for the processed Anno 1800 database."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


DEFAULT_DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "processed"


class AnnoDatabase:
    def __init__(self, data_dir: Path | str = DEFAULT_DATA_DIR) -> None:
        self.data_dir = Path(data_dir)
        self.buildings: list[dict[str, Any]] = self._load("buildings.json")
        self.range_buildings: list[dict[str, Any]] = self._load("range_buildings.json")
        self.products: dict[str, dict[str, Any]] = self._load("products.json")
        self.factories: list[dict[str, Any]] = self._load("factories.json")
        self.items: list[dict[str, Any]] = self._load("items.json")
        self.power_plants: list[dict[str, Any]] = self._load("power_plants.json")

        self._buildings_by_guid: dict[int, dict[str, Any]] = {}
        self._buildings_by_id: dict[str, dict[str, Any]] = {}
        for b in self.buildings:
            if b.get("guid") is not None and int(b["guid"]) not in self._buildings_by_guid:
                self._buildings_by_guid[int(b["guid"])] = b
            if b.get("identifier"):
                self._buildings_by_id[b["identifier"]] = b

        self._factories_by_guid: dict[int, dict[str, Any]] = {
            int(f["guid"]): f for f in self.factories if f.get("guid") is not None
        }

    def _load(self, filename: str) -> Any:
        with (self.data_dir / filename).open(encoding="utf-8") as f:
            return json.load(f)

    def get_building_by_guid(self, guid: int) -> dict[str, Any] | None:
        return self._buildings_by_guid.get(int(guid))

    def get_building_by_id(self, identifier: str) -> dict[str, Any] | None:
        return self._buildings_by_id.get(identifier)

    def get_factory_by_guid(self, guid: int) -> dict[str, Any] | None:
        return self._factories_by_guid.get(int(guid))

    def search_buildings(self, query: str) -> list[dict[str, Any]]:
        q = query.lower()
        return [
            b
            for b in self.buildings
            if q in b.get("name_en", "").lower()
            or q in b.get("name_zh", "").lower()
            or q in b.get("identifier", "").lower()
        ]

    def search_factories(self, query: str) -> list[dict[str, Any]]:
        q = query.lower()
        return [
            f
            for f in self.factories
            if q in f.get("name_en", "").lower()
            or q in f.get("name_zh", "").lower()
            or q in f.get("name", "").lower()
        ]
