"""Shared deterministic integer-allocation helpers for rebalancing math."""

from __future__ import annotations


def allocate_integer_total(total_units: int, weights: list[int], weight_denominator: int) -> list[int]:
    """Allocate integer units proportionally and reconcile exactly to total_units."""
    if total_units < 0:
        raise ValueError("total_units must be non-negative")
    if weight_denominator <= 0:
        raise ValueError("weight_denominator must be positive")
    if not weights:
        return []
    if any(weight < 0 for weight in weights):
        raise ValueError("weights must be non-negative")

    floors: list[int] = []
    remainders: list[tuple[int, int]] = []
    for index, weight in enumerate(weights):
        scaled = total_units * weight
        floor = scaled // weight_denominator
        floors.append(floor)
        remainders.append((scaled % weight_denominator, index))

    remainder_units = total_units - sum(floors)
    for _, index in sorted(remainders, key=lambda item: (-item[0], item[1]))[:remainder_units]:
        floors[index] += 1
    return floors
