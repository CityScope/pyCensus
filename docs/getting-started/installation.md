# Installation

Python 3.10 or newer.

```bash
pip install "pycensus @ git+https://github.com/CityScope/pyCensus.git"
```

## Extras

| Extra | For |
|---|---|
| `stats` | `pycensus.stats` |
| `stats-boosting` | boosted attribution |
| `osm` | OpenStreetMap extracts |
| `gpu` | CUDA GPU (CuPy); the CPU is used without it |

```bash
pip install "pycensus[stats] @ git+https://github.com/CityScope/pyCensus.git"
```

## From a clone

```bash
git clone https://github.com/CityScope/pyCensus.git
cd pyCensus
pip install -e .
```
