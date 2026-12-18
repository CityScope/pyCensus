"""Transport / transit costs: what building and operating public transport costs, by country and mode, from public data.

    from pycensus.transport.transitcosts.worldwide.transit_costs_project import construction_costs   # cost per km by structure, cost per station, country factors
    from pycensus.transport.transitcosts.regions.usa.ntd import operating_costs                      # US operating cost by mode (National Transit Database)
    from pycensus.economy.prices.worldwide.world_bank import price_level                              # price level by country (economy, not transport)
    from pycensus.economy.income.worldwide.world_bank import income                                    # mean income by country

Sources (each module lists its own): the Transit Costs Project data set (NYU Marron Institute) and the US National Transit Database (FTA). Price level and income by country come from the World Bank under ``pycensus.economy``.
The valuation of a network from these tables (vehicles, maintenance, assumptions, ranking and editor) lives in ``transitlos.costs``.
"""
