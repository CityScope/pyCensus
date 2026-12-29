"""download_worldpop_population has no unused parameters."""
import inspect

from pycensus.demography.population.worldwide.worldpop import loader


def test_every_parameter_is_used():
    source = inspect.getsource(loader.download_worldpop_population)
    body = source.split('"""')[-1]
    for name in inspect.signature(loader.download_worldpop_population).parameters:
        assert name in body, name
