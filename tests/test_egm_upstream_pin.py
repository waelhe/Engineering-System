from pathlib import Path
import json


def test_upstream_egm_candidate_does_not_override_the_reviewed_lock():
    root = Path(__file__).resolve().parents[1]
    lock = json.loads((root / "upstream/egm.lock.json").read_text(encoding="utf-8"))

    assert lock["baseline"]["tag"] == "v0.1.1"
    assert lock["baseline"]["commit"] == "dea7761de06ce5b51c177ebb9bba0469f24af5a4"
    assert lock["updatePolicy"]["automaticUpdates"] is False
    assert "run supported native harness probes for brainstorm, draft and review" in lock["updatePolicy"]["requirements"]
    assert "update this lock only after review" in lock["updatePolicy"]["requirements"]
