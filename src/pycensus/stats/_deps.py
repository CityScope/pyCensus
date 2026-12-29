
def need(*names: str) -> list:
    """Import the modules; ``ImportError`` naming the ``stats`` extra if one is missing."""
    try:
        import importlib
        return [importlib.import_module(n) for n in names]
    except ImportError as e:  # pragma: no cover
        raise ImportError('pycensus.stats needs the optional extra: pip install "pycensus[stats]"') from e
