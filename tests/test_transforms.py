from hermes_webhook_router.transforms import apply_transform


def test_transform_pass():
    payload = {"a": 1}
    out = apply_transform({"mode": "pass"}, payload, {})
    assert out == payload and out is not payload


def test_transform_merge():
    assert apply_transform({"mode": "merge", "add": {"b": {"c": 2}}}, {"a": 1}, {}) == {"a": 1, "b": {"c": 2}}


def test_transform_replace_with_placeholders():
    out = apply_transform(
        {"mode": "replace", "payload": {"action": "{payload.action}", "event": "{headers.X-GitHub-Event}"}},
        {"action": "labeled"},
        {"X-GitHub-Event": "issues"},
    )
    assert out == {"action": "labeled", "event": "issues"}


def test_transform_header_placeholders_are_case_insensitive():
    out = apply_transform(
        {"mode": "replace", "payload": {"event": "{headers.X-GitHub-Event}"}},
        {},
        {"x-github-event": "issues"},
    )
    assert out == {"event": "issues"}
