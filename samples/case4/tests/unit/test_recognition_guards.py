from types import SimpleNamespace

import numpy as np
import pytest

from palmprint_workbench.api import server
from palmprint_workbench.domain.templates import TemplateStore, ROI_PIPELINE_ID


@pytest.mark.parametrize("value", [float("nan"), float("inf"), -0.01, 1.01, None])
def test_invalid_gate_outputs_are_not_matches(value):
    with pytest.raises(server.HTTPException) as error:
        server._palm_gate_decision({"palm_probability": value, "reject_probability": 0.2}, threshold=0.1)
    assert error.value.status_code == 503


def test_known_side_is_optional_and_threshold_is_unchanged(tmp_path):
    store = TemplateStore(tmp_path)
    records = [dict(roi_pipeline_id=ROI_PIPELINE_ID, user_id=s, user_name="test", palm_side=s)
               for s in ("left", "right")]
    store.load = lambda _: (np.array([[0.57], [0.76]]), records)
    adapter = SimpleNamespace(compare=lambda q, refs: refs[:, 0])

    def search(**kw):
        options = server.RecognitionOptions(**kw)
        return store.search("demo", adapter, np.ones(1), threshold=0.60, palm_side=options.query_side)

    assert search()["palm_side"] == "right"
    left = search(query_side="left")
    assert left["palm_side"] == "left" and not left["accepted"]
    assert len(left["matches"]) == 1
    for malformed in ([0.99], [0.99, np.nan], [np.inf, 0.6]):
        adapter.compare = lambda q, refs: malformed
        with pytest.raises(ValueError):
            search()
