"""Validate deployment contracts locally without AWS calls or running containers."""

import ast
import json
from pathlib import Path
import re
import sys

import hcl2
import yaml


ROOT = Path(__file__).resolve().parents[2]


def main():
    terraform_files = list((ROOT / "infra/terraform").rglob("*.tf"))
    terraform_files = [p for p in terraform_files if ".terraform" not in p.parts]
    for path in terraform_files:
        with path.open(encoding="utf-8") as file:
            hcl2.load(file)
    for path in (ROOT / "scripts").rglob("*.py"):
        ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    with (ROOT / "infra/terraform/environments/lab/main.tf").open(encoding="utf-8") as file:
        profiles = hcl2.load(file)["locals"][0]["profiles"]
    # Checkov's HCL parser represents some object expressions as a single-item list.
    if isinstance(profiles, list) and len(profiles) == 1:
        profiles = profiles[0]
    assert set(profiles) == {f"P{i}" for i in range(5)}, "Missing experiment profile"
    for profile in profiles.values():
        assert 1 <= profile["min"] <= profile["max"] <= 4
        assert profile["nat"] in (1, 2)
        assert profile["replicas"] in (0, 1)
    assert profiles["P0"]["min"] == 1 and not profiles["P0"]["cache"]
    assert profiles["P4"]["multi_az"] and profiles["P4"]["replicas"] == 1 and profiles["P4"]["nat"] == 2
    root_hcl = (ROOT / "infra/terraform/environments/lab/main.tf").read_text(encoding="utf-8")
    for consumer in ("alb_security_group_id", "app_security_group_id", "db_security_group_id", "cache_security_group_id"):
        assert re.search(rf"\b\w+\s*=\s*module\.security\.{consumer}", root_hcl), "Missing security-group consumer wiring"
    flow = (ROOT / "infra/terraform/modules/observability/main.tf").read_text(encoding="utf-8")
    assert re.search(r'vpc_id\s*=\s*module\.network\.vpc_id', root_hcl)
    assert 'resource "aws_flow_log" "this"' in flow and re.search(r'vpc_id\s*=\s*var\.vpc_id', flow)
    compose = yaml.safe_load((ROOT / "config/compose/aws.yml").read_text(encoding="utf-8"))
    assert set(compose["services"]) == {"frontend", "backend"}, "AWS data stores must stay external"
    assert "ports" not in compose["services"]["backend"], "Backend must stay internal"
    assert compose["services"]["backend"]["env_file"][0]["format"] == "raw"
    assert all(s["read_only"] and "ALL" in s["cap_drop"] for s in compose["services"].values())
    nginx = (ROOT / "config/nginx/aws.conf").read_text(encoding="utf-8")
    assert "location = /healthz/alb" in nginx and "$backend_origin/actuator/health/liveness" in nginx
    assert "proxy_set_header X-Forwarded-Proto $original_proto" in nginx
    assert nginx.count("{") == nginx.count("}"), "Nginx block mismatch"
    user_data = (ROOT / "infra/terraform/modules/compute/user-data.sh.tftpl").read_text(encoding="utf-8")
    assert len(user_data.encode()) < 12000, "Review rendered EC2 User Data size before deployment"
    assert "get-secret-value" not in user_data, "Fetch secret values only in protected runtime code"
    fixture = {
        "region": "ap-northeast-2", "bucket": "synthetic-static-bucket", "bundle_key": "releases/" + "a" * 40 + "/bundle.tar.gz",
        "bundle_sha256": "a" * 64, "runtime_config": "{}", "cloudwatch_config": "{}", "provision_only": "true",
    }
    rendered = re.sub(r"\$\{([a-z_0-9]+)\}", lambda match: fixture[match.group(1)], user_data)
    fixture_dir = ROOT / ".local/terraform-static"
    fixture_dir.mkdir(parents=True, exist_ok=True)
    (fixture_dir / "user-data.sh").write_text(rendered, encoding="utf-8", newline="\n")
    audit = (ROOT / "infra/terraform/environments/recovery/audit.py").read_text(encoding="utf-8")
    ast.parse(audit, filename="recovery/audit.py")
    recovery = rendered + "\ndnf install -y postgresql17\nexport RECOVERY_EVENT_ID='00000000-0000-0000-0000-000000000000' RECOVERY_DATASET_PREFIX='loadfixture'\npython3 - <<'RECOVERY_AUDIT_PY'\n" + audit + "\nRECOVERY_AUDIT_PY\n"
    assert len(recovery.encode()) + 4000 < 16384, "Recovery User Data exceeds EC2 limit with configuration margin"
    (fixture_dir / "recovery-user-data.sh").write_text(recovery, encoding="utf-8", newline="\n")
    assert not re.search(r"(?im)^\s*(aws\s+|terraform\s+.*)(apply|destroy)\b", (ROOT / ".github/workflows/infra-ci.yml").read_text(encoding="utf-8"))
    for path in [ROOT / "AGENTS.md", ROOT / "README.md", ROOT / "docs/INFRASTRUCTURE.md"]:
        assert path.is_file()
    print(json.dumps({"terraform_files": len(terraform_files), "profiles": list(profiles), "contracts": "PASS"}))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as error:
        print(f"Static contract check failed: {type(error).__name__}: {error}", file=sys.stderr)
        sys.exit(1)
