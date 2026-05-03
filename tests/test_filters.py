from hermes_webhook_router.filters import evaluate_expression, evaluate_filters


def test_jmespath_filter_true():
    assert evaluate_expression("action == 'opened'", {"action": "opened"}).passed


def test_jmespath_filter_missing_field_false():
    assert not evaluate_expression("missing == 'x'", {"action": "opened"}).passed


def test_multiple_filters_and_semantics():
    filters = [{"expr": "action == 'labeled'"}, {"expr": "label.name == 'needs-ai'"}]
    passed, results = evaluate_filters(filters, {"action": "labeled", "label": {"name": "other"}})
    assert not passed
    assert len(results) == 2
