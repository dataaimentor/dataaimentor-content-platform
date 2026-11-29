"""Configuration loader for JSON config files and environment overrides."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any


def find_repo_root(start: str | Path | None = None) -> Path:
    """Locate repository root by searching upwards for pyproject.toml."""
    current = Path(start or Path(__file__).resolve()).resolve()
    if current.is_file():
        current = current.parent
    for parent in [current, *current.parents]:
        if (parent / "pyproject.toml").exists():
            return parent
    raise FileNotFoundError("Could not locate repository root containing pyproject.toml")


def load_json_file(path: Path) -> dict[str, Any]:
    """Load a JSON file as a dictionary."""
    with path.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise ValueError(f"Expected JSON object in {path}, got {type(data).__name__}")
    return data


@dataclass(frozen=True)
class PlatformConfig:
    """Aggregated configuration for the content platform."""

    root_dir: Path
    settings: dict[str, Any]
    agents: dict[str, Any]
    models: dict[str, Any]
    strategy: dict[str, Any]
    quality_rules: dict[str, Any]

    def resolve_path(self, key: str) -> Path:
        """Resolve a configured relative path under settings.paths against root_dir."""
        rel = self.settings["paths"][key]
        return (self.root_dir / rel).resolve()

    @property
    def auto_publish(self) -> bool:
        """Return whether auto-publish is enabled (must default to False)."""
        env_val = os.environ.get("AUTO_PUBLISH")
        if env_val is not None:
            return env_val.strip().lower() == "true"
        return bool(self.settings.get("auto_publish", False))


def load_platform_config(root_dir: str | Path | None = None) -> PlatformConfig:
    """Load all platform JSON configuration files from config/."""
    root = Path(root_dir).resolve() if root_dir else find_repo_root()
    cfg_dir = root / "config"
    return PlatformConfig(
        root_dir=root,
        settings=load_json_file(cfg_dir / "settings.json"),
        agents=load_json_file(cfg_dir / "agent_config.json"),
        models=load_json_file(cfg_dir / "model_registry.json"),
        strategy=load_json_file(cfg_dir / "content_strategy.json"),
        quality_rules=load_json_file(cfg_dir / "quality_rules.json"),
    )
