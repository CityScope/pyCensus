import numpy as np

from pycensus.stats.explained import Block, explained_by_blocks, top_columns


def test_blocks_explain_in_and_out_of_sample():
    rng = np.random.default_rng(0)
    n = 600
    x = rng.normal(size=n)
    noise = rng.normal(size=(n, 6))
    y = 2 * x + 0.5 * rng.normal(size=n)
    fold = np.arange(n) % 5
    w = np.ones(n)
    out = explained_by_blocks(y, w, {"X": Block(x), "N": Block(noise, select=2)}, {"x": ("X",), "noise": ("N",)}, fold)
    assert out["x"]["r2_cv"] > 0.9
    assert out["noise"]["r2_cv"] < 0.1
    assert top_columns(np.c_[noise, x], y, w, 1)[0] == 6
