"""Cost is calculated from the pricing table, not guessed."""

from app.pricing import estimate_cost_usd, load_pricing


def test_fake_model_costs_zero() -> None:
    pricing = load_pricing()
    assert estimate_cost_usd("fake-model", 1_000_000, 1_000_000, pricing) == 0.0


def test_cost_uses_input_and_output_rates() -> None:
    pricing = {
        "demo": {"input_per_million_usd": 1.0, "output_per_million_usd": 2.0},
    }
    # 500k input @ $1/M = $0.50; 250k output @ $2/M = $0.50
    assert estimate_cost_usd("demo", 500_000, 250_000, pricing) == 1.0


def test_unknown_model_returns_none() -> None:
    pricing = load_pricing()
    assert estimate_cost_usd("no-such-model", 10, 10, pricing) is None


def test_negative_tokens_rejected() -> None:
    pricing = {"demo": {"input_per_million_usd": 1.0, "output_per_million_usd": 1.0}}
    try:
        estimate_cost_usd("demo", -1, 0, pricing)
        raise AssertionError("expected ValueError")
    except ValueError as err:
        assert "tokens" in str(err).lower()
