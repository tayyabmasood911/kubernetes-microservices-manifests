from pathlib import Path
import shutil
import subprocess
import yaml

ROOT = Path(__file__).resolve().parent.parent


def load_yaml_docs(path: Path) -> list[dict]:
    with path.open("r", encoding="utf-8") as fh:
        return [doc for doc in yaml.safe_load_all(fh) if doc is not None]


def test_all_yaml_files_parse():
    yaml_files = [
        p for p in ROOT.rglob("*.y*ml") if ".git" not in p.parts
    ]
    assert yaml_files, "Expected YAML manifests in repository"
    for path in yaml_files:
        docs = load_yaml_docs(path)
        assert isinstance(docs, list), f"Failed to parse {path}"


def test_fake_healthcheck_removed():
    assert not (ROOT / "scripts" / "healthcheck.sh").exists()


def test_stale_root_manifests_removed():
    for name in ("deployment.yaml", "hpa.yaml", "network-policy.yaml"):
        assert not (ROOT / name).exists(), f"Stale root manifest {name} should be removed"


def test_base_required_manifests_exist():
    expected = [
        "namespace.yaml",
        "serviceaccount.yaml",
        "configmap.yaml",
        "secret.example.yaml",
        "deployment.yaml",
        "service.yaml",
        "ingress.yaml",
        "hpa.yaml",
        "pdb.yaml",
        "resourcequota.yaml",
        "limitrange.yaml",
        "network-policy.yaml",
        "kustomization.yaml",
    ]
    for filename in expected:
        assert (ROOT / "base" / filename).is_file(), f"Missing base/{filename}"


def test_serviceaccount_disables_token_automount():
    docs = load_yaml_docs(ROOT / "base" / "serviceaccount.yaml")
    assert len(docs) == 1
    assert docs[0]["kind"] == "ServiceAccount"
    assert docs[0]["automountServiceAccountToken"] is False


def test_deployment_security_probes_and_ports():
    deployment = load_yaml_docs(ROOT / "base" / "deployment.yaml")[0]
    service = load_yaml_docs(ROOT / "base" / "service.yaml")[0]

    assert deployment["kind"] == "Deployment"
    pod_spec = deployment["spec"]["template"]["spec"]
    assert pod_spec["automountServiceAccountToken"] is False
    assert pod_spec["securityContext"]["runAsNonRoot"] is True

    container = pod_spec["containers"][0]
    sc = container["securityContext"]
    assert sc["allowPrivilegeEscalation"] is False
    assert sc["readOnlyRootFilesystem"] is True
    assert sc["runAsNonRoot"] is True
    assert "ALL" in sc["capabilities"]["drop"]

    assert "requests" in container["resources"]
    assert "limits" in container["resources"]
    for probe in ("startupProbe", "readinessProbe", "livenessProbe"):
        assert probe in container, f"Missing {probe} on container"

    container_port = container["ports"][0]["containerPort"]
    svc_port = service["spec"]["ports"][0]
    assert service["spec"]["type"] == "ClusterIP"
    assert svc_port["port"] == container_port
    assert svc_port["targetPort"] == container_port


def test_ingress_has_class_and_tls():
    ingress = load_yaml_docs(ROOT / "base" / "ingress.yaml")[0]
    assert ingress["kind"] == "Ingress"
    assert ingress["spec"]["ingressClassName"] == "nginx"
    assert ingress["spec"]["tls"], "Ingress must define TLS configuration"


def test_network_policy_default_deny_and_explicit_allows():
    policies = load_yaml_docs(ROOT / "base" / "network-policy.yaml")
    by_name = {p["metadata"]["name"]: p for p in policies}

    assert "default-deny-all" in by_name
    deny = by_name["default-deny-all"]
    assert deny["spec"]["podSelector"] == {}
    assert set(deny["spec"]["policyTypes"]) == {"Ingress", "Egress"}

    # Check an explicit ingress rule allows the container port
    deployment = load_yaml_docs(ROOT / "base" / "deployment.yaml")[0]
    app_port = deployment["spec"]["template"]["spec"]["containers"][0]["ports"][0]["containerPort"]

    ingress_allowed = False
    dns_udp_allowed = False
    dns_tcp_allowed = False
    https_allowed = False

    for policy in policies:
        for rule in policy["spec"].get("ingress", []):
            for port in rule.get("ports", []):
                if port.get("port") == app_port and port.get("protocol", "TCP") == "TCP":
                    ingress_allowed = True
        for rule in policy["spec"].get("egress", []):
            for port in rule.get("ports", []):
                if port.get("port") == 53 and port.get("protocol") == "UDP":
                    dns_udp_allowed = True
                if port.get("port") == 53 and port.get("protocol") == "TCP":
                    dns_tcp_allowed = True
                if port.get("port") == 443 and port.get("protocol", "TCP") == "TCP":
                    https_allowed = True

    assert ingress_allowed, f"NetworkPolicy must allow ingress to port {app_port}"
    assert dns_udp_allowed, "NetworkPolicy must allow DNS UDP egress (53)"
    assert dns_tcp_allowed, "NetworkPolicy must allow DNS TCP egress (53)"
    assert https_allowed, "NetworkPolicy must allow HTTPS egress (443)"


def test_hpa_and_pdb_target_deployment():
    deployment = load_yaml_docs(ROOT / "base" / "deployment.yaml")[0]
    hpa = load_yaml_docs(ROOT / "base" / "hpa.yaml")[0]
    pdb = load_yaml_docs(ROOT / "base" / "pdb.yaml")[0]

    assert hpa["apiVersion"] == "autoscaling/v2"
    assert hpa["spec"]["scaleTargetRef"]["kind"] == "Deployment"
    assert hpa["spec"]["scaleTargetRef"]["name"] == deployment["metadata"]["name"]
    assert pdb["kind"] == "PodDisruptionBudget"
    assert "minAvailable" in pdb["spec"]


def test_kustomize_overlays_render():
    kubectl = shutil.which("kubectl")
    assert kubectl is not None, "kubectl is required to render Kustomize overlays"
    for target in ("base", "overlays/dev", "overlays/staging", "overlays/production"):
        result = subprocess.run(
            [kubectl, "kustomize", str(ROOT / target)],
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode == 0, f"kubectl kustomize {target} failed: {result.stderr}"
        docs = [d for d in yaml.safe_load_all(result.stdout) if d is not None]
        kinds = {d["kind"] for d in docs}
        assert {"Deployment", "Service", "Ingress", "HorizontalPodAutoscaler", "PodDisruptionBudget", "NetworkPolicy"}.issubset(kinds)
