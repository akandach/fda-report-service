"""Configuration loader with priority: .env > YAML > defaults."""

import os
from pathlib import Path
from typing import Optional

import yaml
from dotenv import load_dotenv

from fda_engine.models.config import EngineConfig


class ConfigLoader:
    """Load configuration from multiple sources with priority."""

    def __init__(self, env: Optional[str] = None):
        """
        Initialize config loader.

        Args:
            env: Environment name (development, production, etc.)
        """
        self.env = env or os.getenv("FDA_ENGINE_ENVIRONMENT", "development")
        self.project_root = Path(__file__).parent.parent.parent

    def load(self, config_file: Optional[Path] = None) -> EngineConfig:
        """
        Load configuration with priority: .env > config_file > default YAML > defaults.

        Priority order:
        1. Environment variables (highest priority)
        2. Specified config file
        3. Environment-specific YAML (config/{env}.yaml)
        4. Default YAML (config/development.yaml)
        5. Pydantic defaults (lowest priority)

        Args:
            config_file: Optional path to YAML config file

        Returns:
            Loaded and validated configuration
        """
        # Step 1: Load .env file if exists (sets environment variables)
        self._load_env_file()

        # Step 2: Load YAML config
        config_dict = self._load_yaml_config(config_file)

        # Step 3: Create config (Pydantic will read from environment variables automatically)
        # Environment variables override YAML values
        if config_dict:
            # Merge YAML config with environment variables
            config = EngineConfig(**config_dict)
        else:
            # Use defaults + environment variables only
            config = EngineConfig()

        return config

    def _load_env_file(self) -> None:
        """Load .env file based on environment."""
        env_files = [
            self.project_root / ".env",  # Generic .env
            self.project_root / f".env.{self.env}",  # Environment-specific
            self.project_root / ".env.local",  # Local overrides (not in git)
        ]

        for env_file in env_files:
            if env_file.exists():
                load_dotenv(env_file, override=True)
                print(f"✓ Loaded environment file: {env_file}")

    def _load_yaml_config(self, config_file: Optional[Path] = None) -> dict:
        """Load YAML configuration file."""
        # Priority list of config files to try
        config_files = []

        if config_file:
            config_files.append(config_file)

        # Add environment-specific configs
        config_files.extend([
            self.project_root / "config" / f"{self.env}.yaml",
            self.project_root / "config" / "development.yaml",
            self.project_root / "config" / "default.yaml",
        ])

        for cfg_file in config_files:
            if cfg_file.exists():
                with open(cfg_file, "r") as f:
                    config_dict = yaml.safe_load(f)
                print(f"✓ Loaded YAML config: {cfg_file}")
                return config_dict or {}

        return {}

    def save_yaml_config(self, config: EngineConfig, output_file: Path) -> None:
        """
        Save configuration to YAML file.

        Args:
            config: Configuration to save
            output_file: Output file path
        """
        config_dict = config.model_dump(mode="json", exclude_none=True)

        output_file.parent.mkdir(parents=True, exist_ok=True)

        with open(output_file, "w") as f:
            yaml.dump(config_dict, f, default_flow_style=False, sort_keys=False)

        print(f"✓ Saved configuration to: {output_file}")


def load_config(
    env: Optional[str] = None,
    config_file: Optional[Path] = None,
) -> EngineConfig:
    """
    Load configuration from environment, YAML, or defaults.

    Args:
        env: Environment name (development, production, etc.)
        config_file: Optional path to YAML config file

    Returns:
        Loaded configuration

    Examples:
        # Load from .env.development and config/development.yaml
        config = load_config(env="development")

        # Load from specific file
        config = load_config(config_file=Path("my-config.yaml"))

        # Load from environment variables only
        config = load_config()
    """
    loader = ConfigLoader(env=env)
    return loader.load(config_file=config_file)


def get_config_value(key: str, default=None):
    """
    Get a single config value from environment or YAML.

    Args:
        key: Configuration key (e.g., 'storage.parquet_path')
        default: Default value if not found

    Returns:
        Configuration value
    """
    # Try environment variable first
    env_key = f"FDA_ENGINE_{key.upper().replace('.', '__')}"
    value = os.getenv(env_key)

    if value is not None:
        return value

    # Fall back to loading full config
    config = load_config()
    keys = key.split(".")

    obj = config
    for k in keys:
        if hasattr(obj, k):
            obj = getattr(obj, k)
        else:
            return default

    return obj
