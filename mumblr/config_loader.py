"""
config_loader.py
----------------
Loads config.json from the project directory.
If the file is missing or malformed, writes the default config and returns it.
"""

import json
import os
import sys


def _get_config_dir() -> str:
    if getattr(sys, 'frozen', False):
        return os.path.dirname(sys.executable)
    # Go up one level: mumblr/ package → project root
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


CONFIG_PATH = os.path.join(_get_config_dir(), "config.json")

DEFAULTS = {
    "hotkey": "right ctrl",
    "model_size": "medium",
    "language": "en",
    "device": "cuda",
    "compute_type": "float16",
    "vad_filter": True,
    "beam_size": 3,
    "auto_paste": True,
    "overlay_position": "bottom-center",
    "overlay_opacity": 0.9,
    "model_hotkey": "",
    "enable_hotkey": "",
}


def load_config() -> dict:
    """Return the config dict, creating config.json with defaults if absent."""
    if not os.path.exists(CONFIG_PATH):
        _write_defaults()
        return dict(DEFAULTS)

    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        # Fill in any missing keys from defaults
        for key, value in DEFAULTS.items():
            data.setdefault(key, value)
        return data
    except (json.JSONDecodeError, OSError) as exc:
        print(f"[config] Could not read config.json ({exc}), using defaults.")
        _write_defaults()
        return dict(DEFAULTS)


def save_config(config: dict) -> None:
    """Write the given config dict to config.json."""
    try:
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(config, f, indent=2)
        print(f"[config] Saved config to {CONFIG_PATH}")
    except OSError as exc:
        print(f"[config] Could not write config.json: {exc}")


def _write_defaults() -> None:
    try:
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(DEFAULTS, f, indent=2)
        print(f"[config] Created default config at {CONFIG_PATH}")
    except OSError as exc:
        print(f"[config] Could not write config.json: {exc}")
