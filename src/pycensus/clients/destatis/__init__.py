"""Germany census sources: common geography plumbing plus one submodule per source.

Technical aspects:
    ``geography`` has real, keyless GISCO NUTS boundaries (nation/state/
    district). ``destatis`` (GENESIS-Online population) needs a real
    registered account (key ``destatis_genesis``). The Bundesagentur fuer Arbeit
    sources (``ba`` jobs by workplace, ``ba_pendler`` commuters) live in the
    topic folders ``economy/employment`` and ``transport/mobility``.
"""

from pycensus.clients.destatis import api, constants, destatis, geography, utils

__all__ = ["api", "constants", "destatis", "geography", "utils"]
