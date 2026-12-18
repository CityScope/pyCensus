from pycensus.transport.mobility.regions.spain import ine_urban


def test_ine_urban_reads_the_tab_separated_table(tmp_path):
    d = tmp_path / "spain" / "ine_urban"
    d.mkdir(parents=True)
    head = "Total Nacional\tMunicipios\tIndicadores\tSexo\tPeriodo\tTotal\n"
    rows = [("Barcelona", "Porcentaje de desplazamientos al trabajo en transporte público (Porcentaje)", "Total", "2021", "42,7"),
            ("Barcelona", "Porcentaje de desplazamientos al trabajo en coche (Porcentaje)", "Total", "2021", "24,2"),
            ("Barcelona", "Porcentaje de desplazamientos al trabajo a pie (Porcentaje)", "Total", "2021", "15,9"),
            ("Barcelona", "Duración media del desplazamiento al trabajo (Minutos)", "Total", "2021", "51,4"),
            ("Barcelona", "Porcentaje de desplazamientos al trabajo en coche (Porcentaje)", "Mujeres", "2021", "20,0"),
            ("Barcelona", "Porcentaje de desplazamientos al trabajo en coche (Porcentaje)", "Total", "2020", '""')]
    (d / "urban_69334.csv").write_text(head + "".join(f"Total Nacional\t{m}\t{i}\t{s}\t{p}\t{v}\n" for m, i, s, p, v in rows), encoding="utf-8")
    got = ine_urban.municipalities(2021, str(tmp_path))
    assert got == {"Barcelona": {"transit_share": 0.427, "car_share": 0.242, "walk_share": 0.159, "minutes": 51.4}}
    assert set(ine_urban.municipalities(cache_dir=str(tmp_path))["Barcelona"]) == {"2021"}
