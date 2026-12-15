"""Qualification consumes the integrated runner's complete, strict k=3 gate."""
import copy
import json

import pytest

from tools.l3_apps_verify import checked_results


@pytest.mark.parametrize("defect", [None, "missing", "duplicate", "fallback", "oracle", "engine", "gate"])
def test_qualification_evidence_requires_every_bound_driver_triple(tmp_path, defect):
    specs = [{"episode_id": "one", "drivers": ["playwright", "agent_browser"]}]
    rows = [{"task_id": f"l3_one__{driver}", "attempt": attempt, "status": "pass", "engine": "chrome"}
            for driver in specs[0]["drivers"] for attempt in (1, 2, 3)]
    gate = {"passed": True}
    if defect == "missing":
        rows.pop()
    elif defect == "duplicate":
        rows[-1] = copy.deepcopy(rows[-2])
    elif defect == "fallback":
        rows[0]["fallback_used"] = True
    elif defect == "oracle":
        rows[0]["l3"] = {"oracle_break": {"index": 1}}
    elif defect == "engine":
        rows[0]["engine"] = "moli"
    elif defect == "gate":
        gate["passed"] = False
    (tmp_path / "results.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows))
    (tmp_path / "l3_gate.json").write_text(json.dumps(gate))
    if defect:
        with pytest.raises(ValueError, match="integrated Chrome qualification"):
            checked_results(tmp_path, specs)
    else:
        assert len(checked_results(tmp_path, specs)) == 6
