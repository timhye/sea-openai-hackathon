from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

from pydantic import Field
from pydantic_settings import (
    BaseSettings,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
    YamlConfigSettingsSource,
)


CONFIG_PATH = Path(__file__).resolve().parents[1] / "config" / "config.yaml"


class Settings(BaseSettings):
    openai_api_key: str = ""
    main_model: str = "gpt-4o-mini"
    cheap_model: str = "gpt-4o-mini"
    embedding_model: str = "text-embedding-3-small"
    max_depth: int = Field(default=3, ge=1, le=5)
    bfs_k: int = Field(default=8, ge=1, le=20)
    max_children_l2: int = Field(default=4, ge=1, le=8)
    max_children_l3: int = Field(default=3, ge=1, le=8)
    query_top_k: int = Field(default=5, ge=1, le=20)
    query_history_turns: int = Field(default=3, ge=1, le=10)
    agent_mode: Literal["deterministic", "openai"] = "deterministic"

    model_config = SettingsConfigDict(
        env_file=".env",
        yaml_file=str(CONFIG_PATH),
        env_prefix="MAKDS_",
        extra="ignore",
    )

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        return (
            init_settings,
            env_settings,
            dotenv_settings,
            YamlConfigSettingsSource(settings_cls),
        )


def load_settings(**overrides: Any) -> Settings:
    """Create settings with optional explicit overrides."""
    return Settings(**overrides)


settings = load_settings()
