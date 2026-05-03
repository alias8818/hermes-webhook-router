STATUS_SCHEMA = {
    "type": "object",
    "properties": {"config_path": {"type": "string", "description": "Path to webhook-router.yaml"}},
}

TEST_SCHEMA = {
    "type": "object",
    "properties": {
        "config_path": {"type": "string"},
        "route": {"type": "string"},
        "payload": {"type": "object"},
        "headers": {"type": "object"},
        "forward": {"type": "boolean"},
    },
    "required": ["route", "payload"],
}
