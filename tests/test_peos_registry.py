from pathlib import Path
import json

from jsonschema import Draft202012Validator, FormatChecker

from tools.peos_validate import validate_registry, validate_w3_base_comparisons, validate_w3_check_evidence, validate_w3_review_threads


def test_w0_inventory_is_consistent():
    assert validate_registry(Path(__file__).resolve().parents[1]) == []


def test_tracking_shards_are_not_merge_candidates():
    root = Path(__file__).resolve().parents[1]
    payload = json.loads((root / "registry/peos/app-java-v3.open-prs.json").read_text(encoding="utf-8"))
    by_number = {record["number"]: record for record in payload["records"]}
    assert all(by_number[number]["merge_policy"] == "tracking_only" for number in range(806, 812))
    assert all(by_number[number]["allowed_to_merge"] is False for number in range(806, 812))


def test_journey_j29_source_anomaly_is_retained():
    root = Path(__file__).resolve().parents[1]
    payload = json.loads((root / "registry/peos/app-java-v3.journeys.json").read_text(encoding="utf-8"))
    assert any(item["id"] == "W0-JOURNEY-001" and "J29" in item["affected_journeys"]
               for item in payload["anomalies"])
    j29 = next(item for item in payload["records"] if item["journey_id"] == "J29")
    assert j29["source_occurrences"] == 2


def test_w1_operations_snapshot_keeps_runtime_and_observability_truth():
    root = Path(__file__).resolve().parents[1]
    payload = json.loads((root / "registry/peos/app-java-v3.operations.json").read_text(encoding="utf-8"))
    by_id = {record["id"]: record for record in payload["records"]}
    assert by_id["OPS-RAILWAY-001"]["state"] == "offline"
    assert by_id["OPS-GRAFANA-001"]["state"] == "no_series"
    assert by_id["OPS-GRAFANA-003"]["state"] == "no_alert_rules"
    assert by_id["OPS-GRAFANA-004"]["state"] == "no_notification_destination"
    assert by_id["OPS-GITHUB-002"]["state"] == "open_incident"
    # OAuth secrets and service-account tokens must never enter PEOS source control.
    serialized = json.dumps(payload).lower()
    assert "client_secret" not in serialized
    assert "service_account_token" not in serialized


def test_w2_module_boundary_inventory_preserves_maven_and_modulith_graphs():
    root = Path(__file__).resolve().parents[1]
    payload = json.loads((root / "registry/peos/app-java-v3.module-boundaries.json").read_text(encoding="utf-8"))
    by_logical = {record["module_name"]: record for record in payload["records"]}
    by_maven = {record["module_id"]: record for record in payload["maven_modules"]}

    assert payload["source"]["commit_sha"] == "8b1d2a82bf5c870d88ffc7d5d05e36bb06175c26"
    assert len(by_logical) == 30
    assert len(by_maven) == 30
    assert by_maven["marketplace-platform-infra"]["modulith_modules"] == ["shared"]
    assert set(by_maven["marketplace-app"]["modulith_modules"]) == {"app", "admin", "config"}
    assert by_maven["marketplace-edge"]["modulith_modules"] == []
    assert by_logical["admin"]["declaration"]["path"] == "marketplace-app/src/main/java/com/marketplace/admin/package-info.java"
    assert by_logical["config"]["declaration"]["path"] == "marketplace-app/src/main/java/com/marketplace/config/package-info.java"
    assert by_maven["marketplace-edge"]["reactor_role"] == "standalone_edge_bff"
    assert {name for name, item in by_logical.items()
            if item["declaration"]["placement"] == "type"} == {
                "availability", "disputes", "ledger", "notifications", "provider"
            }
    assert all(item["domain_ownership"] == "not_adjudicated" for item in payload["records"])
    assert "catalog :: catalog-spi" in by_logical["messaging"]["allowed_dependencies"]
    assert "catalog :: catalog-spi" in by_logical["realestate"]["allowed_dependencies"]


def test_w1_recheck_records_partial_recovery_without_claiming_operational_readiness():
    root = Path(__file__).resolve().parents[1]
    payload = json.loads((root / "registry/peos/app-java-v3.operations.json").read_text(encoding="utf-8"))
    by_id = {record["id"]: record for record in payload["records"]}

    railway = by_id["OPS-RAILWAY-003"]
    assert railway["state"] == "deployment_succeeded_last_aggregate_probe_degraded"
    http = next(item["value"] for item in railway["evidence"] if item["kind"] == "http_probe_log")
    statuses = {item["path"]: item["status"] for item in http["probes"]}
    assert statuses["/actuator/health/liveness"] == 200
    assert statuses["/actuator/health/readiness"] == 200
    assert statuses["/actuator/health"] == 503
    eventbus = next(item["value"] for item in railway["evidence"] if item["kind"] == "application_metric")
    assert eventbus["metric"] == "marketplace_eventbus_stale"
    assert eventbus["value"] == 3

    grafana = by_id["OPS-GRAFANA-005"]
    assert grafana["state"] == "metrics_ingested_alert_delivery_unconfigured"
    alerting = next(item["value"] for item in grafana["evidence"] if item["kind"] == "grafana_alerting_read")
    assert alerting["grafana_managed_alert_rule_count"] == 0
    assert alerting["contact_point_count"] == 0
    assert alerting["root_notification_receiver"] == "empty"

    pr = by_id["OPS-GITHUB-003"]
    assert pr["state"] == "repair_pr_deployed_open_unreviewed"
    details = pr["evidence"][0]["value"]
    assert details["merged"] is False
    assert details["review_count"] == 0

    serialized = json.dumps(payload).lower()
    assert "client_secret" not in serialized
    assert "service_account_token" not in serialized

def test_w3_capability_candidates_are_source_linked_and_not_current_proof():
    root = Path(__file__).resolve().parents[1]
    capabilities = json.loads((root / "registry/peos/app-java-v3.capabilities.json").read_text(encoding="utf-8"))
    journeys = json.loads((root / "registry/peos/app-java-v3.journeys.json").read_text(encoding="utf-8"))
    by_journey = {item["journey_id"]: item for item in journeys["records"]}

    assert capabilities["kind"] == "capability_registry"
    assert capabilities["anomalies"] == []
    assert capabilities["source"]["repository"] == "waelhe/app-java-v3"
    assert capabilities["source"]["commit_sha"] == journeys["source"]["commit_sha"]
    assert len(capabilities["records"]) == 35
    assert {item["source_journey_id"] for item in capabilities["records"]} == set(by_journey)

    for item in capabilities["records"]:
        journey = by_journey[item["source_journey_id"]]
        assert item["title"] == journey["title"]
        assert item["documented_module_names"] == journey.get("owning_modules_as_documented", [])
        assert item["source_journey_status_authority"] == "historical_source_snapshot_only"
        assert item["acceptance_state"] == "candidate_not_adjudicated"
        assert item["module_mapping_status"] == "not_adjudicated"
        assert set(item["verification"][surface] for surface in ("backend", "android", "admin", "provider", "production")) == {"not_revalidated"}
        assert item["verification"]["tested_head_sha"] is None
        assert item["verification"]["workflow_run_ids"] == []


def test_w3_schema_rejects_promoting_historical_candidate_to_verified():
    root = Path(__file__).resolve().parents[1]
    schema = json.loads((root / "schemas/peos-capabilities.schema.json").read_text(encoding="utf-8"))
    payload = json.loads((root / "registry/peos/app-java-v3.capabilities.json").read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    assert not list(Draft202012Validator(schema).iter_errors(payload))

    payload["records"][0]["acceptance_state"] = "verified"
    assert list(Draft202012Validator(schema).iter_errors(payload))


def test_w4_critical_risk_snapshot_is_exact_sha_bound_and_conservative():
    root = Path(__file__).resolve().parents[1]
    payload = json.loads((root / "registry/peos/app-java-v3.critical-risks.json").read_text(encoding="utf-8"))
    assert payload["kind"] == "critical_risk_registry"
    assert payload["source"]["commit_sha"] == "8b1d2a82bf5c870d88ffc7d5d05e36bb06175c26"
    assert len(payload["records"]) == 7
    by_id = {item["risk_id"]: item for item in payload["records"]}
    assert len(by_id) == 7
    for item in payload["records"]:
        assert item["pull_request"]["head_sha"] == item["checks"]["head_sha"]
        assert item["closure_evidence"] is None
        assert item["status"] != "closed_verified"
        if item["review"]["approval_on_current_head"]:
            assert item["review"]["latest_sha"] == item["pull_request"]["head_sha"]

    a1 = by_id["W4-A1-001"]
    assert a1["status"] == "blocked_owner_decision"
    assert a1["pull_request"]["number"] == 832
    assert any("owner-gate recommendation" in fact for fact in a1["assessment"]["confirmed_facts"])

    a3 = by_id["W4-A3-001"]
    assert a3["status"] == "partial_candidate"
    assert a3["pull_request"]["behind_by"] == 2
    assert any("recognize()" in gap for gap in a3["assessment"]["blocking_gaps"])

    g3 = by_id["W4-G3-001"]
    assert g3["status"] == "partial_candidate"
    assert any("version" in gap.lower() for gap in g3["assessment"]["blocking_gaps"])
    assert any("provider" in unknown for unknown in g3["assessment"]["unknowns"])


def test_w4_schema_rejects_closing_a_risk_without_post_merge_evidence():
    root = Path(__file__).resolve().parents[1]
    schema = json.loads((root / "schemas/peos-critical-risks.schema.json").read_text(encoding="utf-8"))
    payload = json.loads((root / "registry/peos/app-java-v3.critical-risks.json").read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    assert not list(Draft202012Validator(schema).iter_errors(payload))

    payload["records"][0]["status"] = "closed_verified"
    assert list(Draft202012Validator(schema).iter_errors(payload))

    payload["records"][0]["status"] = "blocked_owner_decision"
    payload["records"][0]["closure_evidence"] = {
        "merged_pr_number": 832,
        "merge_commit_sha": "1" * 40,
        "verified_main_sha": payload["source"]["commit_sha"],
        "main_contains_merge_commit": True,
        "post_merge_workflow_url": "https://github.com/waelhe/app-java-v3/actions/runs/1",
        "post_merge_conclusion": "success"
    }
    assert list(Draft202012Validator(schema).iter_errors(payload))



def test_w5_w6_w7_snapshots_are_schema_valid_and_keep_unknowns_explicit():
    root = Path(__file__).resolve().parents[1]
    schema = json.loads((root / "schemas/peos-current-evidence.schema.json").read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    paths = {
        "w3_pr_queue_snapshot": "registry/peos/app-java-v3.w3-pr-queue.json",
        "w5_backend_commerce_snapshot": "registry/peos/app-java-v3.w5-backend-commerce.json",
        "w6_client_delivery_snapshot": "registry/peos/clients.w6-current.json",
        "w7_operations_snapshot": "registry/peos/operations.w7-current.json",
    }
    payloads = {}
    for kind, relative_path in paths.items():
        payload = json.loads((root / relative_path).read_text(encoding="utf-8"))
        assert payload["kind"] == kind
        expected_snapshot_date = "2026-12-28" if kind == "w3_pr_queue_snapshot" else "2026-11-21"
        assert payload["snapshot_date"] == expected_snapshot_date
        assert not list(Draft202012Validator(schema, format_checker=FormatChecker()).iter_errors(payload))
        payloads[kind] = payload

    w3 = payloads["w3_pr_queue_snapshot"]
    w3_by_number = {item["pr_number"]: item for item in w3["records"]}
    assert len(w3_by_number) == 26
    assert w3["open_pr_count"] == 26
    assert w3["sources"][0]["commit_sha"] == "7a37aa95253899e46808d7d8081db016c90d070a"
    assert w3_by_number[787]["merge_policy"] == "single_full_commerce_candidate"
    assert w3_by_number[787]["base_relation"] == "base_behind_current_main"
    assert w3_by_number[787]["base_comparison"]["ahead_by"] == 5
    assert w3_by_number[787]["base_comparison"]["behind_by"] == 0
    assert all(w3_by_number[number]["merge_policy"] == "tracking_only_do_not_merge" for number in range(806, 812))
    assert all(w3_by_number[number]["base_relation"] == "base_behind_current_main" for number in range(806, 812))
    assert w3_by_number[840]["draft"] is True
    assert 837 not in w3_by_number
    assert w3["special_rules"]["stacked_prs"] == []
    assert w3["dispositions"][0]["pr_number"] == 837
    assert w3["dispositions"][0]["merged"] is True
    assert w3["dispositions"][0]["merge_commit_is_candidate_head"] is False
    assert w3["dispositions"][0]["candidate_comparison"]["status"] == "ahead"
    assert w3["dispositions"][0]["candidate_comparison"]["ahead_by"] == 6
    assert w3["dispositions"][0]["candidate_comparison"]["behind_by"] == 0
    assert w3_by_number[879]["merge_policy"] == "not_authorized_pending_adjudication"
    assert w3_by_number[880]["category"] == "adversarial_governance_review"
    assert sum(item["base_branch"] == "main" for item in w3["records"]) == 26
    assert sum(item["base_relation"] == "base_matches_current_main" for item in w3["records"]) == 0
    assert sum(item["base_relation"] == "base_behind_current_main" for item in w3["records"]) == 26
    assert sum(item["base_relation"] == "base_diverged_from_current_main" for item in w3["records"]) == 0
    assert w3["base_sha_distribution"] == {
        "45ea725ab052b4ec71c52c75324c2c24f3a0bd3f": 2,
        "ce9d93f1b4cd78ddcb71448f27b93c5b60c42b4f": 19,
        "5969f00578961be291ef3ad6b7f90fb6aa275bdc": 5,
    }

    w5 = {item["pr_number"]: item for item in payloads["w5_backend_commerce_snapshot"]["records"]}
    assert w5[787]["state"] == "open"
    assert w5[842]["state"] == "merged"
    assert any(item["conclusion"] == "failure" for item in w5[840]["checks"])
    assert w5[832]["state"] == "open"

    w6 = {item["surface"]: item for item in payloads["w6_client_delivery_snapshot"]["records"]}
    assert "Expo SDK" in w6["android"]["runtime"]
    assert w6["android"]["journey_state"] == "not_revalidated"
    assert w6["admin"]["journey_state"] == "not_revalidated"

    w7 = {item["surface"]: item for item in payloads["w7_operations_snapshot"]["records"]}
    assert w7["production_backend"]["service_state"] == "online"
    assert w7["production_backend"]["latest_attempt"]["state"] == "failed"
    assert w7["alerting_and_routing"]["notification_policy_receiver"] == "empty"
    assert w7["alerting_and_routing"]["alert_rules_read_result"] == "null"



def _w3_pull(number, base_branch="main", base_sha="1" * 40, head_branch=None, head_sha=None):
    head_branch = head_branch or f"feature/pr-{number}"
    head_sha = head_sha or (f"{number:040x}"[-40:])
    return {
        "number": number,
        "title": f"PR {number}",
        "html_url": f"https://github.com/waelhe/app-java-v3/pull/{number}",
        "state": "open",
        "draft": False,
        "mergeable": True,
        "changed_files": 2,
        "commits": 1,
        "updated_at": "2026-11-21T10:00:00Z",
        "base": {
            "ref": base_branch,
            "sha": base_sha,
            "repo": {"full_name": "waelhe/app-java-v3"},
        },
        "head": {
            "ref": head_branch,
            "sha": head_sha,
            "repo": {"full_name": "waelhe/app-java-v3"},
        },
    }


def test_w3_capture_preserves_governed_queue_and_quarantines_new_prs():
    from tools.capture_w3_pr_queue import build_snapshot

    main_sha = "a" * 40
    candidate_sha = "b" * 40
    candidate_branch = "integration/saleor-full-commerce-20261021"
    pulls = [
        _w3_pull(787, base_sha=main_sha, head_branch=candidate_branch, head_sha=candidate_sha),
        *[
            _w3_pull(number)
            for number in (806, 807, 808, 809, 810, 811)
        ],
        _w3_pull(
            837,
            base_branch=candidate_branch,
            base_sha="c" * 40,
            head_branch="docs/stacked",
            head_sha="d" * 40,
        ),
        _w3_pull(999),
    ]
    previous = {
        "records": [
            {
                "pr_number": number,
                "category": "commerce_review_shard" if 806 <= number <= 811 else "review",
                "merge_policy": "tracking_only_do_not_merge" if 806 <= number <= 811 else "ordinary_review_required",
                "assessment": "Retain approved prior classification.",
            }
            for number in (787, 806, 807, 808, 809, 810, 811, 837)
        ]
    }
    snapshot = build_snapshot(
        "waelhe/app-java-v3",
        main_sha,
        pulls,
        previous,
        {
            "status": "ahead",
            "ahead_by": 3,
            "behind_by": 0,
            "html_url": f"https://github.com/waelhe/app-java-v3/compare/{'c' * 40}...{candidate_sha}",
        },
        "2026-11-21",
        base_comparisons={
            "1" * 40: {
                "status": "ahead",
                "ahead_by": 1,
                "behind_by": 0,
                "merge_base_commit": {"sha": "1" * 40},
                "html_url": f"https://github.com/waelhe/app-java-v3/compare/{'1' * 40}...{main_sha}",
            }
        },
    )
    by_number = {item["pr_number"]: item for item in snapshot["records"]}
    assert snapshot["open_pr_count"] == 9
    assert by_number[787]["merge_policy"] == "single_full_commerce_candidate"
    assert by_number[787]["base_relation"] == "base_matches_current_main"
    assert by_number[806]["base_relation"] == "base_behind_current_main"
    assert by_number[806]["base_comparison"]["ahead_by"] == 1
    assert by_number[806]["base_comparison"]["behind_by"] == 0
    assert all(by_number[number]["merge_policy"] == "tracking_only_do_not_merge" for number in range(806, 812))
    assert by_number[837]["base_relation"] == "stacked_base_behind_candidate"
    assert snapshot["special_rules"]["stacked_prs"][0]["candidate_head_sha"] == candidate_sha
    assert by_number[999]["category"] == "unclassified"
    assert by_number[999]["merge_policy"] == "not_authorized_pending_adjudication"


def test_w3_capture_fails_closed_when_a_governed_pr_disappears_or_stack_is_invalid():
    from tools.capture_w3_pr_queue import CaptureError, build_snapshot

    main_sha = "a" * 40
    candidate_sha = "b" * 40
    candidate_branch = "integration/saleor-full-commerce-20261021"
    numbers = [787, 806, 807, 808, 809, 810, 811, 837]
    pulls = [
        _w3_pull(
            number,
            base_branch=candidate_branch if number == 837 else "main",
            base_sha="c" * 40 if number == 837 else main_sha,
            head_branch=candidate_branch if number == 787 else f"feature/{number}",
            head_sha=candidate_sha if number == 787 else f"{number:040x}"[-40:],
        )
        for number in numbers
    ]
    previous = {"records": [{"pr_number": number, "category": "existing", "merge_policy": "ordinary_review_required"} for number in numbers]}
    try:
        build_snapshot("waelhe/app-java-v3", main_sha, pulls[:-1], previous)
        assert False, "missing governed PR must fail closed"
    except CaptureError as exc:
        assert "Governed PRs" in str(exc)

    try:
        build_snapshot(
            "waelhe/app-java-v3", main_sha, pulls, previous,
            {"status": "diverged", "ahead_by": 2, "behind_by": 1},
        )
        assert False, "diverged stacked PR must fail closed"
    except CaptureError as exc:
        assert "ancestor" in str(exc)


def test_w3_api_pagination_reads_every_page(monkeypatch):
    from tools import capture_w3_pr_queue

    calls = []

    def fake_api_get(path, token):
        calls.append(path)
        if path.endswith("&page=1"):
            return [{"number": index} for index in range(100)]
        return [{"number": 101}]

    monkeypatch.setattr(capture_w3_pr_queue, "api_get", fake_api_get)
    results = capture_w3_pr_queue.api_pages("/repos/waelhe/app-java-v3/pulls?state=open", "token")
    assert len(results) == 101
    assert calls[-1].endswith("page=2")


def test_w3_capture_requires_compare_evidence_for_stale_main_base():
    from tools.capture_w3_pr_queue import CaptureError, build_snapshot

    main_sha = "a" * 40
    candidate_sha = "b" * 40
    candidate_branch = "integration/saleor-full-commerce-20261021"
    numbers = [787, 806, 807, 808, 809, 810, 811, 837]
    pulls = [
        _w3_pull(
            number,
            base_branch=candidate_branch if number == 837 else "main",
            base_sha="c" * 40 if number == 837 else "1" * 40,
            head_branch=candidate_branch if number == 787 else f"feature/{number}",
            head_sha=candidate_sha if number == 787 else f"{number:040x}"[-40:],
        )
        for number in numbers
    ]
    previous = {"records": [{"pr_number": number, "category": "known", "merge_policy": "ordinary_review_required"} for number in numbers]}
    try:
        build_snapshot(
            "waelhe/app-java-v3", main_sha, pulls, previous,
            {"status": "ahead", "ahead_by": 3, "behind_by": 0},
        )
        assert False, "stale main-targeting PRs must have compare evidence"
    except CaptureError as exc:
        assert "Compare API evidence is required" in str(exc)


def test_w3_capture_classifies_diverged_main_base_as_not_synchronized():
    from tools.capture_w3_pr_queue import build_snapshot

    main_sha = "a" * 40
    candidate_sha = "b" * 40
    candidate_branch = "integration/saleor-full-commerce-20261021"
    numbers = [787, 806, 807, 808, 809, 810, 811, 837]
    pulls = [
        _w3_pull(
            number,
            base_branch=candidate_branch if number == 837 else "main",
            base_sha="c" * 40 if number == 837 else ("1" * 40 if number == 806 else main_sha),
            head_branch=candidate_branch if number == 787 else f"feature/{number}",
            head_sha=candidate_sha if number == 787 else f"{number:040x}"[-40:],
        )
        for number in numbers
    ]
    previous = {"records": [{"pr_number": number, "category": "known", "merge_policy": "ordinary_review_required"} for number in numbers]}
    snapshot = build_snapshot(
        "waelhe/app-java-v3", main_sha, pulls, previous,
        {"status": "ahead", "ahead_by": 3, "behind_by": 0},
        base_comparisons={
            "1" * 40: {
                "status": "diverged",
                "ahead_by": 2,
                "behind_by": 1,
                "merge_base_commit": {"sha": "e" * 40},
                "html_url": "https://github.com/compare/diverged",
            }
        },
    )
    by_number = {item["pr_number"]: item for item in snapshot["records"]}
    assert by_number[806]["base_relation"] == "base_diverged_from_current_main"
    assert by_number[806]["base_comparison"]["status"] == "diverged"
    assert by_number[807]["base_relation"] == "base_matches_current_main"


def test_w3_live_capture_compares_each_distinct_stale_main_base_once(monkeypatch):
    from tools import capture_w3_pr_queue

    main_sha = "a" * 40
    stale_base = "1" * 40
    candidate_sha = "b" * 40
    stack_base = "c" * 40
    candidate_branch = "integration/saleor-full-commerce-20261021"
    numbers = [787, 806, 807, 808, 809, 810, 811, 837]
    detailed = {
        number: _w3_pull(
            number,
            base_branch=candidate_branch if number == 837 else "main",
            base_sha=stack_base if number == 837 else (main_sha if number == 787 else stale_base),
            head_branch=candidate_branch if number == 787 else f"feature/{number}",
            head_sha=candidate_sha if number == 787 else f"{number:040x}"[-40:],
        )
        for number in numbers
    }
    api_calls = []

    def fake_api_get(path, token):
        api_calls.append(path)
        if path == "/repos/waelhe/app-java-v3":
            return {"default_branch": "main"}
        if path == "/repos/waelhe/app-java-v3/commits/main":
            return {"sha": main_sha}
        if path.startswith("/repos/waelhe/app-java-v3/pulls/"):
            return detailed[int(path.rsplit("/", 1)[1])]
        if path.endswith(f"/compare/{stale_base}...{main_sha}"):
            return {
                "status": "ahead", "ahead_by": 1, "behind_by": 0,
                "merge_base_commit": {"sha": stale_base},
                "html_url": f"https://github.com/waelhe/app-java-v3/compare/{stale_base}...{main_sha}",
            }
        if path.endswith(f"/compare/{stack_base}...{candidate_sha}"):
            return {
                "status": "ahead", "ahead_by": 3, "behind_by": 0,
                "merge_base_commit": {"sha": stack_base},
                "html_url": f"https://github.com/waelhe/app-java-v3/compare/{stack_base}...{candidate_sha}",
            }
        raise AssertionError(f"Unexpected GitHub API path: {path}")

    monkeypatch.setattr(capture_w3_pr_queue, "api_get", fake_api_get)
    monkeypatch.setattr(
        capture_w3_pr_queue,
        "api_pages",
        lambda path, token: [{"number": number} for number in numbers],
    )
    previous = {"records": [
        {"pr_number": number, "category": "known", "merge_policy": "ordinary_review_required"}
        for number in numbers
    ]}

    snapshot = capture_w3_pr_queue.capture("waelhe/app-java-v3", "read-only-token", previous)
    by_number = {item["pr_number"]: item for item in snapshot["records"]}

    assert snapshot["open_pr_count"] == 8
    assert sum(path.endswith(f"/compare/{stale_base}...{main_sha}") for path in api_calls) == 1
    assert sum(path.endswith(f"/compare/{stack_base}...{candidate_sha}") for path in api_calls) == 1
    assert by_number[806]["base_relation"] == "base_behind_current_main"
    assert by_number[806]["base_comparison"]["ahead_by"] == 1
    assert by_number[837]["base_relation"] == "stacked_base_behind_candidate"


def test_w3_base_comparison_validator_accepts_all_current_exact_base_proofs():
    root = Path(__file__).resolve().parents[1]
    payload = json.loads((root / "registry/peos/app-java-v3.w3-pr-queue.json").read_text(encoding="utf-8"))
    assert validate_w3_base_comparisons(payload) == []


def test_w3_base_comparison_validator_rejects_missing_stale_base_proof():
    root = Path(__file__).resolve().parents[1]
    payload = json.loads((root / "registry/peos/app-java-v3.w3-pr-queue.json").read_text(encoding="utf-8"))
    stale = next(item for item in payload["records"] if item["pr_number"] == 787)
    stale["base_comparison"] = None
    errors = validate_w3_base_comparisons(payload)
    assert any("missing its base Compare API proof" in error for error in errors)


def test_w3_base_comparison_validator_rejects_wrong_current_main_pin():
    root = Path(__file__).resolve().parents[1]
    payload = json.loads((root / "registry/peos/app-java-v3.w3-pr-queue.json").read_text(encoding="utf-8"))
    stale = next(item for item in payload["records"] if item["pr_number"] == 787)
    stale["base_comparison"]["current_main_sha"] = "0" * 40
    errors = validate_w3_base_comparisons(payload)
    assert any("not bound to the captured current main SHA" in error for error in errors)


def test_w3_base_comparison_validator_rejects_incorrect_relation_label():
    root = Path(__file__).resolve().parents[1]
    payload = json.loads((root / "registry/peos/app-java-v3.w3-pr-queue.json").read_text(encoding="utf-8"))
    stale = next(item for item in payload["records"] if item["pr_number"] == 787)
    stale["base_relation"] = "base_matches_current_main"
    errors = validate_w3_base_comparisons(payload)
    assert any("does not match Compare API result" in error for error in errors)


def test_w3_base_comparison_validator_rejects_non_integer_or_negative_counts():
    root = Path(__file__).resolve().parents[1]
    payload = json.loads((root / "registry/peos/app-java-v3.w3-pr-queue.json").read_text(encoding="utf-8"))
    stale = next(item for item in payload["records"] if item["pr_number"] == 787)
    stale["base_comparison"]["ahead_by"] = True
    errors = validate_w3_base_comparisons(payload)
    assert any("ahead/behind counts must be non-negative integers" in error for error in errors)


def test_w3_base_comparison_validator_rejects_mismatched_comparison_url():
    root = Path(__file__).resolve().parents[1]
    payload = json.loads((root / "registry/peos/app-java-v3.w3-pr-queue.json").read_text(encoding="utf-8"))
    stale = next(item for item in payload["records"] if item["pr_number"] == 787)
    stale["base_comparison"]["compare_url"] = "https://github.com/owner/repo/compare/wrong...sha"
    errors = validate_w3_base_comparisons(payload)
    assert any("URL does not match the exact base/main SHA pair" in error for error in errors)



def test_w3_current_exact_head_check_evidence_covers_current_queue():
    root = Path(__file__).resolve().parents[1]
    queue = json.loads(
        (root / "registry/peos/app-java-v3.w3-pr-queue.json").read_text(encoding="utf-8")
    )
    evidence = json.loads(
        (root / "registry/peos/app-java-v3.w3-pr-checks.json").read_text(encoding="utf-8")
    )
    assert evidence["snapshot_date"] == "2026-12-28"
    assert evidence["sources"][0]["commit_sha"] == queue["sources"][0]["commit_sha"]
    assert evidence["open_pr_count"] == queue["open_pr_count"] == 26
    assert len(evidence["records"]) == 26
    assert validate_w3_check_evidence(evidence, queue) == []

    summary = {k: 0 for k in ("checks", "reviews", "statuses", "current_reviews", "approvals", "changes", "coderabbit", "coderabbit_coverage")}
    for item in evidence["records"]:
        summary["checks"] += len(item["check_runs"])
        summary["reviews"] += len(item["reviews"])
        summary["statuses"] += len(item["commit_statuses"])
        summary["current_reviews"] += item["check_summary"]["current_head_review_count"]
        summary["approvals"] += item["check_summary"]["current_head_approval_count"]
        summary["changes"] += item["check_summary"]["current_head_changes_requested_count"]
        summary["coderabbit"] += item["check_summary"]["current_head_coderabbit_review_count"]
        summary["coderabbit_coverage"] += item["check_summary"]["current_head_coderabbit_file_declaration_count"]
    assert summary == {
        "checks": 781, "reviews": 652, "statuses": 26,
        "current_reviews": 9, "approvals": 2, "changes": 0,
        "coderabbit": 5, "coderabbit_coverage": 0,
    }

    stale = json.loads(json.dumps(evidence))
    stale_record = next(item for item in stale["records"] if item["pr_number"] == 820)
    stale_record["head_sha"] = "0" * 40
    errors = validate_w3_check_evidence(stale, queue)
    assert any("refs/state/draft do not match" in item for item in errors)

    stale = json.loads(json.dumps(evidence))
    status_record = next(item for item in stale["records"] if item["pr_number"] == 820)
    status_record["commit_statuses"][0]["queried_sha"] = "0" * 40
    errors = validate_w3_check_evidence(stale, queue)
    assert any("commit status" in item and "queried exact head_sha" in item for item in errors)


def test_w3_historical_check_evidence_remains_bound_to_its_archived_queue():
    root = Path(__file__).resolve().parents[1]
    queue = json.loads(
        (root / "registry/peos/history/app-java-v3.w3-pr-queue-2026-11-29.json").read_text(encoding="utf-8")
    )
    evidence = json.loads(
        (root / "registry/peos/history/app-java-v3.w3-pr-checks-2026-11-29.json").read_text(encoding="utf-8")
    )
    current_queue = json.loads(
        (root / "registry/peos/app-java-v3.w3-pr-queue.json").read_text(encoding="utf-8")
    )
    assert evidence["snapshot_date"] == queue["snapshot_date"] == "2026-11-29"
    assert queue["sources"][0]["commit_sha"] == evidence["sources"][0]["commit_sha"]
    assert validate_w3_check_evidence(evidence, queue) == []
    assert validate_w3_check_evidence(evidence, current_queue)



def test_w3_2026_12_21_queue_checks_and_threads_remain_immutable_history():
    root = Path(__file__).resolve().parents[1]
    queue = json.loads(
        (root / "registry/peos/history/app-java-v3.w3-pr-queue-2026-12-21.json").read_text(encoding="utf-8")
    )
    checks = json.loads(
        (root / "registry/peos/history/app-java-v3.w3-pr-checks-2026-12-21.json").read_text(encoding="utf-8")
    )
    threads = json.loads(
        (root / "registry/peos/history/app-java-v3.w3-review-threads-2026-12-21.json").read_text(encoding="utf-8")
    )
    current = json.loads(
        (root / "registry/peos/app-java-v3.w3-pr-queue.json").read_text(encoding="utf-8")
    )
    assert queue["snapshot_date"] == checks["snapshot_date"] == threads["snapshot_date"] == "2026-12-21"
    assert queue["open_pr_count"] == checks["open_pr_count"] == threads["open_pr_count"] == 31
    assert queue["sources"][0]["commit_sha"] == checks["sources"][0]["commit_sha"] == threads["sources"][0]["commit_sha"]
    assert current["snapshot_date"] == "2026-12-28"
    assert current["open_pr_count"] == 26
    assert queue["sources"][0]["commit_sha"] != current["sources"][0]["commit_sha"]

def test_w3_current_queue_records_pr837_as_merged_disposition_not_open_stack():
    root = Path(__file__).resolve().parents[1]
    queue = json.loads(
        (root / "registry/peos/app-java-v3.w3-pr-queue.json").read_text(encoding="utf-8")
    )
    records = {item["pr_number"]: item for item in queue["records"]}
    disposition = next(item for item in queue["dispositions"] if item["pr_number"] == 837)
    assert 837 not in records
    assert disposition["state"] == "closed"
    assert disposition["merged"] is True
    assert disposition["candidate_pr"] == 787
    assert disposition["merge_commit_sha"] != records[787]["head_sha"]
    assert disposition["candidate_head_sha"] == records[787]["head_sha"]
    assert disposition["candidate_comparison"]["status"] == "ahead"
    assert disposition["candidate_comparison"]["ahead_by"] == 6
    assert disposition["candidate_comparison"]["behind_by"] == 0
    assert disposition["candidate_comparison"]["merge_base_sha"] == disposition["merge_commit_sha"]


def test_w3_review_thread_snapshot_covers_all_current_heads_without_claiming_approval():
    root = Path(__file__).resolve().parents[1]
    queue = json.loads(
        (root / "registry/peos/app-java-v3.w3-pr-queue.json").read_text(encoding="utf-8")
    )
    threads = json.loads(
        (root / "registry/peos/app-java-v3.w3-review-threads.json").read_text(encoding="utf-8")
    )
    checks = json.loads(
        (root / "registry/peos/app-java-v3.w3-pr-checks.json").read_text(encoding="utf-8")
    )

    assert threads["snapshot_date"] == "2026-12-28"
    assert threads["captured_pr_count"] == threads["open_pr_count"] == queue["open_pr_count"] == 26
    assert threads["total_threads"] == 932
    assert threads["resolved_threads"] == 471
    assert threads["unresolved_threads"] == 461
    assert validate_w3_review_threads(threads, queue) == []

    records = {item["pr_number"]: item for item in threads["records"]}
    checks_by_pr = {item["pr_number"]: item for item in checks["records"]}
    # Closed discussion threads are not an approval signal.
    assert records[787]["unresolved_count"] == 0
    assert checks_by_pr[787]["check_summary"]["current_head_approval_count"] == 0

    tracking_unresolved = sum(records[number]["unresolved_count"] for number in range(806, 812))
    ordinary_unresolved = sum(records[number]["unresolved_count"] for number in (833, 840))
    assert tracking_unresolved == 452
    assert ordinary_unresolved == 9


def test_w3_review_thread_snapshot_rejects_stale_heads_and_inconsistent_counts():
    root = Path(__file__).resolve().parents[1]
    queue = json.loads(
        (root / "registry/peos/app-java-v3.w3-pr-queue.json").read_text(encoding="utf-8")
    )
    threads = json.loads(
        (root / "registry/peos/app-java-v3.w3-review-threads.json").read_text(encoding="utf-8")
    )

    stale = json.loads(json.dumps(threads))
    next(item for item in stale["records"] if item["pr_number"] == 880)["head_sha"] = "0" * 40
    errors = validate_w3_review_threads(stale, queue)
    assert any("not bound to the current queued head SHA" in error for error in errors)

    stale = json.loads(json.dumps(threads))
    next(item for item in stale["records"] if item["pr_number"] == 833)["unresolved_count"] += 1
    errors = validate_w3_review_threads(stale, queue)
    assert any("unresolved_count summary is inconsistent" in error for error in errors)


def test_w3_pr816_resolved_threads_are_reflected_in_current_capture():
    root = Path(__file__).resolve().parents[1]
    threads = json.loads(
        (root / "registry/peos/app-java-v3.w3-review-threads.json").read_text(encoding="utf-8")
    )
    record = next(item for item in threads["records"] if item["pr_number"] == 816)
    assert record["thread_count"] == 25
    assert record["resolved_count"] == 25
    assert record["unresolved_count"] == 0


def test_w3_pr840_thread_inventory_retains_the_owner_gated_email_policy():
    root = Path(__file__).resolve().parents[1]
    threads = json.loads(
        (root / "registry/peos/app-java-v3.w3-review-threads.json").read_text(encoding="utf-8")
    )
    record = next(item for item in threads["records"] if item["pr_number"] == 840)
    unresolved = [item for item in record["threads"] if not item["is_resolved"]]
    assert record["thread_count"] == 22
    assert record["resolved_count"] == 21
    assert record["unresolved_count"] == 1
    assert unresolved[0]["id"] == "PRRT_kwDOSDmQP869pAcs"
