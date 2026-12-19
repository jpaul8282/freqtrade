import json
from pathlib import Path

CONFIG = Path(__file__).resolve().parents[3] / "config_examples" / "config_kraken_eur_dryrun.json"

def test_kraken_eur_config_is_dry_run_only():
    config = json.loads(CONFIG.read_text())
    assert config["exchange"]["name"] == "kraken"
    assert config["stake_currency"] == "EUR"
    assert config["fiat_display_currency"] == "EUR"
    assert config["dry_run"] is True
    assert config["initial_state"] == "stopped"
    assert config["force_entry_enable"] is False
    assert config["exchange"]["key"] == ""
    assert config["exchange"]["secret"] == ""
