"""
Runtime configuration.

Machine-specific values (data folders, output folder, private file paths) are
kept out of the code and read from a YAML file, in this order of precedence:

1. Environment variables, e.g. ``TRENDING_CSV_DATA_DIR=/data/prices``
2. The file named by ``$TRENDING_CONFIG``, else ``config.yml`` at the repo
   root, else the legacy ``~/qstrader.yml``
3. The defaults below (folders relative to the repo root)

Copy ``config.example.yml`` to ``config.yml`` to get started; ``config.yml``
is git-ignored.
"""
import os

import yaml
from munch import munchify

ENV_VAR_ROOT = "TRENDING"
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LEGACY_CONFIG_FILENAME = os.path.expanduser("~/qstrader.yml")


def _default_config_filename():
    explicit = os.environ.get(ENV_VAR_ROOT + "_CONFIG")
    if explicit:
        return explicit
    local = os.path.join(REPO_ROOT, "config.yml")
    if os.path.exists(local):
        return local
    return LEGACY_CONFIG_FILENAME


DEFAULT_CONFIG_FILENAME = _default_config_filename()

DEFAULTS = {
    # Daily OHLCV CSVs, one file per ticker (<TICKER>.csv)
    "CSV_DATA_DIR": os.path.join(REPO_ROOT, "data"),
    # Tearsheets, trade logs and other backtest artefacts
    "OUTPUT_DIR": os.path.join(REPO_ROOT, "output"),
    # Point-in-time S&P 500 universe built by scripts/download_sp500_data.py
    "UNIVERSE_DIR": os.path.join(REPO_ROOT, "data"),
}

TEST = munchify({
    "CSV_DATA_DIR": "data",
    "OUTPUT_DIR": "out",
    "UNIVERSE_DIR": "data",
})


def _apply_env_overrides(conf):
    for key in list(conf.keys()):
        env_key = "%s_%s" % (ENV_VAR_ROOT, key.upper())
        if env_key in os.environ:
            conf[key] = os.environ[env_key]
    return conf


def from_file(fname=None, testing=False):
    """
    Load configuration as an attribute-accessible dict (``config.CSV_DATA_DIR``).

    Missing keys fall back to ``DEFAULTS``; a missing file is not an error.
    """
    if testing:
        return TEST
    fname = os.path.expanduser(fname or DEFAULT_CONFIG_FILENAME)
    conf = dict(DEFAULTS)
    if os.path.exists(fname):
        with open(fname) as fd:
            conf.update(yaml.safe_load(fd) or {})
    else:
        print("No config file at '%s'; using defaults. "
              "Copy config.example.yml to config.yml to customise." % fname)
    conf = _apply_env_overrides(conf)
    for key, value in conf.items():
        if key.endswith("_DIR") or key.endswith("_PATH"):
            conf[key] = os.path.expanduser(str(value))
    return munchify(conf)
