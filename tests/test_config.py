import pytest

from hermes_webhook_router.config import parse_config


def test_duplicate_listen_paths_rejected():
    with pytest.raises(ValueError, match="duplicate"):
        parse_config(
            {
                "routes": {
                    "a": {"listen_path": "/x", "forward_url": "http://a"},
                    "b": {"listen_path": "/x", "forward_url": "http://b"},
                }
            }
        )
