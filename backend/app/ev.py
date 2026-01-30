from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class EVComponent:
    parameter_key: str
    score: int
    weight: float
    weighted_log: float


def compute_ev(scores: dict[str, int], effort: int, weights: dict[str, float]) -> tuple[float, float, list[EVComponent]]:
    if effort < 1 or effort > 5:
        raise ValueError("effort must be between 1 and 5")
    if set(scores.keys()) != set(weights.keys()):
        missing = set(weights.keys()) - set(scores.keys())
        extra = set(scores.keys()) - set(weights.keys())
        raise ValueError(f"score keys mismatch. missing={sorted(missing)} extra={sorted(extra)}")
    weighted_logs: list[EVComponent] = []
    for key, weight in weights.items():
        score = scores[key]
        if score < 1 or score > 5:
            raise ValueError("scores must be between 1 and 5")
        weighted_log = weight * math.log(score)
        weighted_logs.append(EVComponent(key, score, weight, weighted_log))
    numerator = math.exp(sum(item.weighted_log for item in weighted_logs))
    ev = numerator / effort
    return round(ev, 6), round(numerator, 6), weighted_logs
