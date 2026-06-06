from app.config import settings

def test_config_defaults():
    assert settings.main_model == "gpt-4o-mini"
    assert settings.cheap_model == "gpt-4o-mini"
    assert settings.embedding_model == "text-embedding-3-small"
    assert settings.max_depth == 3
    assert settings.bfs_k == 8
    assert settings.max_children_l2 == 4
    assert settings.max_children_l3 == 3
    assert settings.query_top_k == 5
