from checkout_limit import CheckoutLimiter


def test_token_refill_and_independent_clients():
    now = 0
    limit = CheckoutLimiter(clock=lambda: now)
    assert [limit.retry_after("first") for _ in range(10)] == [0] * 10
    assert limit.retry_after("first") == 6
    assert limit.retry_after("second") == 0
    now = 5
    assert limit.retry_after("first") == 1
    now = 6
    assert limit.retry_after("first") == 0
    assert limit.retry_after("first") == 6
    now = 66
    assert [limit.retry_after("first") for _ in range(10)] == [0] * 10
