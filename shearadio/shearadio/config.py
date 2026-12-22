"""Paths and a tiny JSON settings store (~/.config/shearadio/config.json)."""
from __future__ import annotations

import json
import os
from pathlib import Path

APP = "shearadio"
HOME_URL = "https://github.com/fourzerosix/SHEAradio"


def _base(var: str, *default: str) -> Path:
    v = os.environ.get(var)
    return Path(v) if v else Path(os.path.expanduser("~")).joinpath(*default)


def config_path() -> Path:
    return _base("XDG_CONFIG_HOME", ".config") / APP / "config.json"


def data_dir() -> Path:
    return _base("XDG_DATA_HOME", ".local", "share") / APP


def record_dir(cfg: dict) -> Path:
    return Path(os.path.expanduser(cfg.get("record_dir") or "~/Music/SHEAradio"))


def socket_path() -> Path:
    run = os.environ.get("XDG_RUNTIME_DIR")
    return (Path(run) if run and os.path.isdir(run) else data_dir()) / "shearadio.sock"


def load() -> dict:
    try:
        d = json.loads(config_path().read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def save(cfg: dict) -> None:
    p = config_path()
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(p)
    except OSError:
        pass


def adopt() -> None:
    """If you used this radio under its first name, bring your favorites and settings along (copies, the originals stay)."""
    import shutil
    for new, old in ((data_dir() / "stations.db", data_dir().parent / "freqenstein" / "stations.db"),
                     (config_path(), config_path().parent.parent / "freqenstein" / "config.json")):
        try:
            if old.exists() and not new.exists():
                new.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(old, new)
        except OSError:
            pass
