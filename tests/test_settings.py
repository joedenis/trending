from trending import settings


def test_missing_file_falls_back_to_defaults(tmp_path):
    conf = settings.from_file(str(tmp_path / "missing.yml"))
    assert conf.CSV_DATA_DIR == settings.DEFAULTS["CSV_DATA_DIR"]


def test_file_values_and_env_overrides(tmp_path, monkeypatch):
    cfg = tmp_path / "config.yml"
    cfg.write_text("CSV_DATA_DIR: /prices\nOUTPUT_DIR: ~/out\n")
    monkeypatch.setenv("TRENDING_CSV_DATA_DIR", "/override")

    conf = settings.from_file(str(cfg))

    assert conf.CSV_DATA_DIR == "/override"
    assert not conf.OUTPUT_DIR.startswith("~")  # user paths are expanded
    assert conf.UNIVERSE_DIR == settings.DEFAULTS["UNIVERSE_DIR"]
