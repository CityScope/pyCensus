from typing import Sequence

def need(*names: Sequence[str]) -> list:
    try:
        import importlib
        return [importlib.import_module(n) for n in names]
    except ImportError as e:  # pragma: no cover
        raise ImportError('pycensus.stats needs the optional extra: pip install "pycensus[stats]"') from e
