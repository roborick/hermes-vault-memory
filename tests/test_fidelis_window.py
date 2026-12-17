"""Synthetic controls for the optional probe. These never contact Ollama."""

import pytest

from bakeoff.check_fidelis import probe_window


def sample(text, *, truncate=True):
    if not truncate:
        return 400, {"error": "the input length exceeds the context length"}
    visible = text[:100]
    return 200, {"embeddings": [[1, int(visible.endswith("APPLES"))]], "prompt_eval_count": len(visible)}


def test_probe_changes_only_the_tail_and_reports_server_counts():
    text, result = probe_window(sample)
    assert text.endswith("APPLES")
    assert result["short_suffix_equal"] is False
    assert result["long_suffix_equal"] is True
    assert result["prompt_eval_counts"] == [100, 100]


def test_distinct_long_vectors_are_reported_as_observed():
    def variable(text, **kwargs):
        if kwargs:
            return sample(text, **kwargs)
        return sample(text[-12:])

    assert probe_window(variable)[1]["long_suffix_equal"] is False


@pytest.mark.parametrize("response", [(400, {"error": "bad request"}), (200, {"embeddings": [[1]]})])
def test_rejects_ambiguous_length_control(response):
    with pytest.raises(RuntimeError, match="inconclusive"):
        probe_window(lambda text, **opts: response if opts else sample(text))


def test_constant_or_missing_embeddings_cannot_establish_truncation():
    with pytest.raises(RuntimeError, match="Short suffix"):
        probe_window(lambda text: (200, {"embeddings": [[1]]}))
    with pytest.raises(RuntimeError, match="nonempty"):
        probe_window(lambda text: (200, {"embeddings": []}))
