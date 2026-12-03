from __future__ import annotations

from typing import Any
from core.results.result_models import BaseResult


class ComparisonEngine:
    """Compares first-class result objects across models or thermodynamic conditions."""

    def compare(self, left: BaseResult, right: BaseResult) -> dict[str, Any]:
        l_map = left.summary_dict()
        r_map = right.summary_dict()
        numeric_deltas: dict[str, float] = {}
        for k, lv in l_map.items():
            if k in ("id", "kind", "model", "backend", "device"):
                continue
            rv = r_map.get(k)
            if isinstance(lv, (int, float)) and isinstance(rv, (int, float)):
                numeric_deltas[f"delta_{k}"] = round(float(rv) - float(lv), 6)
        return {
            "left_id": left.result_id,
            "right_id": right.result_id,
            "kind_match": left.kind == right.kind,
            "left": l_map,
            "right": r_map,
            "deltas": numeric_deltas,
        }
