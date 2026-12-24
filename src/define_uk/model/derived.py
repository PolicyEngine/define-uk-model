"""Growth factors recovered from the cached run's own exogenous columns.

A growth factor printed to 4 significant figures is too coarse to compound
over 72 quarters. Where the variable it drives is printed and exogenous,
the factor can be recovered from that one column. Each function here opens
one column and no other, so no factor can be chosen to fit GDP or any other
solved variable (tests/test_derived_growth.py).
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Sequence

SIM_START = 144  # 2023Q1; the row before it, 2022Q4, is the last data quarter
WORLD_DEMAND_COLUMN = "RoW_DR"


def read_column(path: Path | str, column: str) -> list[float]:
    """One column of a cached ``Variables_*.csv``; every other is dropped."""
    with Path(path).open(newline="") as fh:
        rows = csv.reader(fh)
        i = next(rows).index(column)
        return [float(r[i]) if r[i] not in ("", "NA") else float("nan")
                for r in rows]


def constant_growth(values: Sequence[float], start: int = SIM_START) -> float:
    """The constant factor that takes ``values`` from the last data quarter
    to the final one."""
    first, last = values[start - 1], values[-1]
    return (last / first) ** (1.0 / (len(values) - start))


def fit_world_demand_growth(path: Path | str) -> float:
    """Eq. (372)'s factor from the printed world-demand path alone, to the
    five decimals ``empirical.ROW_DG_IMPLIED`` keeps."""
    return round(constant_growth(read_column(path, WORLD_DEMAND_COLUMN)), 5)


WORLD_PRICE_COLUMN = "P_F"


def world_price_growth(path: Path | str) -> list[float]:
    """Eq. (376)'s quarterly factor: the printed foreign price level over its
    own previous quarter. The first row has no previous quarter and is nan."""
    p = read_column(path, WORLD_PRICE_COLUMN)
    return [float("nan")] + [b / a for a, b in zip(p, p[1:])]
