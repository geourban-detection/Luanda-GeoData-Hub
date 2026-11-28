from __future__ import annotations

from datetime import date
from typing import Any, Protocol


class Provider(Protocol):
    def get_feature(self, scene_id: str) -> dict[str, Any] | None: ...

    def resolve_asset(
        self,
        feature: dict[str, Any],
        asset_name: str,
    ) -> dict[str, Any] | None: ...

    def search(
        self,
        start: date,
        end: date,
        bbox: list[float],
        cloud_max: float,
        limit: int,
    ) -> list[dict[str, Any]]: ...
