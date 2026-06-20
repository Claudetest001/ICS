def test_packages_import() -> None:
    import ics_sim
    import ics_vda

    assert ics_sim.__name__ == "ics_sim"
    assert ics_vda.__name__ == "ics_vda"
