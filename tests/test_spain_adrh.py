"""The reader of INE's income atlas: its number formats and the province of a table."""
import pandas as pd

from pycensus.economy.income.regions.spain.adrh import loader


def test_numbers_in_the_three_formats():
    s = pd.Series(["69,5", "17.698", "14.781,0", "..", None])
    assert loader._number(s, thousands=True).round(3).tolist()[:3] == [69.5, 17.698, 14.781]
    assert loader._number(s)[2] == 14781.0
    assert loader._number(s)[3:].isna().all()


def test_province_is_that_of_most_rows(monkeypatch):
    class Answer:
        def iter_content(self, _):
            yield "\n".join(["Municipios\tTotal", "0311902006 Sant Joan d'Alacant\t1", *["07001 Alaró\t1"] * 40]).encode("utf-8-sig")

        def close(self):
            pass

    monkeypatch.setattr(loader.requests, "get", lambda *a, **k: Answer())
    assert loader._province_of(30887) == "07"
