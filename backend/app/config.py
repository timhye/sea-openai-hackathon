from __future__ import annotations
from typing import Tuple, Type
from pydantic_settings import BaseSettings, PydanticBaseSettingsSource, SettingsConfigDict, YamlConfigSettingsSource


class Settings(BaseSettings):
    # Secret — must come from .env or environment, never from YAML
    openai_api_key: str

    # Tuneable params — defaults here, overridden by config.yaml, overridden again by env vars
    main_model: str = "gpt-4o-mini"
    cheap_model: str = "gpt-4o-mini"
    embedding_model: str = "text-embedding-3-small"
    max_depth: int = 3
    bfs_k: int = 8
    max_children_l2: int = 4
    max_children_l3: int = 3
    query_top_k: int = 5
    semantic_link_max_candidates: int = 24
    semantic_link_max_edges: int = 8
    semantic_link_per_node_limit: int = 3
    semantic_link_min_similarity: float = 0.72
    checkpoint_backend: str = "memory"
    checkpoint_db_uri: str | None = None
    checkpoint_path: str = "graphify-out/langgraph-checkpoints.sqlite"
    enable_legacy_concept_graph: bool = True

    model_config = SettingsConfigDict(
        env_file=".env",
        yaml_file="config/config.yaml",
        extra="ignore",
    )

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: Type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> Tuple[PydanticBaseSettingsSource, ...]:
        # Priority (highest → lowest): env vars → .env → config.yaml → defaults
        return env_settings, dotenv_settings, YamlConfigSettingsSource(settings_cls), init_settings


settings = Settings()
