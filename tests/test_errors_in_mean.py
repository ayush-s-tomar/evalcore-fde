from evalcore.certify import summarize


def test_errors_count_as_zero_inside_mean_value():
    r = {"results": [{"verdicts": [{"check": "c", "status": "pass", "value": 1.0},
                                   {"check": "c", "status": "error", "value": None},
                                   {"check": "c", "status": "error", "value": None}]}],
         "run_verdicts": [], "latency": {}}
    assert abs(summarize(r)["c"]["mean_value"] - 1 / 3) < 1e-9
