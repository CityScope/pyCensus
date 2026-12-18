"""Chain of controls: add control blocks one after the other, in any order, and read how the fit and the influence of every variable change."""
from __future__ import annotations

import itertools
import math
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .partial import heldout_ridge_r2, partial_slopes


@dataclass
class ControlSets:
    """Fit and partial slopes of every subset of control blocks (computed once, orders are read from it).

    Attributes:
        blocks: Block names.
        r2: Held-out R2 per subset (frozenset of block names).
        slopes: Partial slope of every target per subset.
        reference: Slope of the reference target with no controls (the unit of relative influence).
    """

    blocks: list[str]
    r2: dict[frozenset, float] = field(default_factory=dict)
    slopes: dict[frozenset, pd.Series] = field(default_factory=dict)
    reference: float = float("nan")

    def table(self) -> pd.DataFrame:
        """One row per subset: blocks, held-out R2 and every target's slope / reference slope."""
        rows = []
        for s, r in self.r2.items():
            rows.append({"controls": "+".join(b for b in self.blocks if b in s) or "none", "n_blocks": len(s), "r2": r,
                         **{f"rel_{k}": v / self.reference for k, v in self.slopes[s].items()}})
        return pd.DataFrame(rows).sort_values("r2", ascending=False).reset_index(drop=True)

    def orders(self, influence_of: dict[str, str] | None = None) -> pd.DataFrame:
        """Every order of the blocks: the R2 gain and the relative influence at each step.

        Args:
            influence_of: Maps a block to the target whose influence is read when the block enters (default: target with the block's name).

        Returns:
            Rows (order, step, block, r2_before, r2_after, gain, rel_influence).
        """
        influence_of = influence_of or {b: b for b in self.blocks}
        out = []
        for perm in itertools.permutations(self.blocks):
            prior: frozenset = frozenset()
            for step, b in enumerate(perm, 1):
                after = prior | {b}
                t = influence_of.get(b, b)
                out.append({"order": ">".join(perm), "step": step, "block": b, "r2_before": self.r2[prior], "r2_after": self.r2[after],
                            "gain": self.r2[after] - self.r2[prior], "rel_influence": self.slopes[prior][t] / self.reference if t in self.slopes[prior] else np.nan})
                prior = after
        return pd.DataFrame(out)

    def shapley(self) -> pd.Series:
        """Average R2 gain of each block over all orders (order-free share of the fit)."""
        n = len(self.blocks)
        out = {}
        for b in self.blocks:
            rest = [x for x in self.blocks if x != b]
            tot = 0.0
            for r in range(n):
                wgt = math.factorial(r) * math.factorial(n - r - 1) / math.factorial(n)
                for s in itertools.combinations(rest, r):
                    s = frozenset(s)
                    tot += wgt * (self.r2[s | {b}] - self.r2[s])
            out[b] = tot
        return pd.Series(out, name="shapley_r2")


def evaluate_control_sets(blocks: dict[str, np.ndarray], y: np.ndarray, w: np.ndarray, groups: np.ndarray, targets: dict[str, np.ndarray],
                          reference: str, base: np.ndarray | None = None, group_effects: bool = True) -> ControlSets:
    """Fit every subset of control blocks once: held-out R2 on new groups and the partial slope of every target.

    Args:
        blocks: Control blocks, name -> design columns (n, m), e.g. ``spline_basis`` of income.
        y: Outcome.
        w: Weights.
        groups: Group label (metro) per row; held-out folds are whole groups.
        targets: Standardised variables whose influence is read, name -> 1-D. Must contain ``reference`` (e.g. density).
        reference: Target whose slope with no controls is the unit of influence (2 = twice as strong, same sign).
        base: Columns always included (e.g. the density basis).
        group_effects: Group fixed effects in the fit and the slopes.

    Returns:
        ControlSets (use ``.table()``, ``.orders()``, ``.shapley()``).

    Example:
        >>> from pycensus.stats import synthetic, design
        >>> d = synthetic.make_census(2000, 20)
        >>> bl = {"INC": design.spline_basis(d.income, 5, True), "POV": design.spline_basis(d.poverty, 5, True)}
        >>> cs = evaluate_control_sets(bl, d.score.values, d.w.values, d.group.values, {"density": d.density.values}, "density", group_effects=False)
        >>> len(cs.r2)
        4
    """
    names = list(blocks)
    T = np.column_stack([targets[k] for k in targets])
    tn = list(targets)
    g = groups if group_effects else None
    ref = partial_slopes(y, T, None, w, g)[tn.index(reference)]
    cs = ControlSets(names, reference=float(ref))
    for r in range(len(names) + 1):
        for sub in itertools.combinations(names, r):
            C = np.hstack([c for c in ([base] if base is not None else []) + [blocks[b] for b in sub]]) if (sub or base is not None) else None
            key = frozenset(sub)
            cs.r2[key] = heldout_ridge_r2(C, y, w, groups, group_effects)
            cs.slopes[key] = pd.Series(partial_slopes(y, T, C, w, g), index=tn)
    return cs
