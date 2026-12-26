"""Monitor the public xRocket OpenAPI, not customer/payment data."""
import argparse
import hashlib
import json
import re
import subprocess
import urllib.request
from pathlib import Path

URLS = {
    "production": "https://pay.api.xrocket.exchange/api/docs-json",
    "testnet": "https://pay.api.testnet.xrocket.exchange/api/docs-json",
}
METHODS = {"get", "post", "put", "patch", "delete", "head", "options", "trace"}
MAX_BYTES = 8 * 1024 * 1024
BASELINE = Path(__file__).with_name("xrocket_api_baseline.json")


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":"), allow_nan=False)


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def normalize(value, key=""):
    if isinstance(value, dict):
        return {
            k: normalize(v, k)
            for k, v in value.items()
            if not (k in {"description", "summary"} and isinstance(v, str))
        }
    if isinstance(value, list):
        result = [normalize(v) for v in value]
        if key in {"required", "enum", "security", "parameters"}:
            result.sort(key=canonical)
        return result
    return value


def snapshot(spec):
    if not isinstance(spec, dict) or not str(spec.get("openapi", "")).startswith("3."):
        raise ValueError("Not an OpenAPI 3 document")
    paths = spec.get("paths")
    components = spec.get("components")
    if not isinstance(paths, dict) or not paths or not isinstance(components, dict):
        raise ValueError("Missing paths/components")
    result = {}
    count = 0
    for route, item in paths.items():
        if not isinstance(item, dict) or not route.startswith("/"):
            raise ValueError("Invalid OpenAPI path")
        for method, operation in item.items():
            if method in METHODS:
                if not isinstance(operation, dict) or not isinstance(operation.get("responses"), dict):
                    raise ValueError("Invalid OpenAPI operation")
                result[f"operation {method.upper()} {route}"] = digest(normalize(operation))
                count += 1
        extra = {k: v for k, v in item.items() if k not in METHODS}
        if extra:
            result[f"path {route}"] = digest(normalize(extra))
    if not count:
        raise ValueError("Empty OpenAPI operation list")
    for group, items in components.items():
        if not isinstance(items, dict):
            raise ValueError("Invalid OpenAPI components")
        for name, item in items.items():
            result[f"component {group}/{name}"] = digest(normalize(item))
            if group == "schemas" and isinstance(item, dict):
                properties = item.get("properties", {})
                if isinstance(properties, dict):
                    for field, value in properties.items():
                        result[f"property {group}/{name}/{field}"] = digest(normalize(value))
    for key in ("openapi", "jsonSchemaDialect", "security", "servers", "webhooks", "public"):
        if key in spec:
            result[f"metadata {key}"] = digest(normalize(spec[key]))
    result["metadata API version"] = digest(spec.get("info", {}).get("version"))
    return result


def changes(old, new):
    return {
        "added": sorted(new.keys() - old.keys()),
        "removed": sorted(old.keys() - new.keys()),
        "changed": sorted(k for k in old.keys() & new.keys() if old[k] != new[k]),
    }


def drift_id(current):
    return digest(current)[:20]


def safe_label(value):
    return re.sub(r"[^a-zA-Z0-9._:/{} ()-]", "?", value)[:240]


def report(baseline, current):
    lines = []
    for env in URLS:
        delta = changes(baseline.get(env, {}), current.get(env, {}))
        if not any(delta.values()):
            continue
        lines.append(f"## {env}")
        for kind, names in delta.items():
            if names:
                lines.append(f"**{kind.capitalize()} ({len(names)})**")
                lines.extend(f"- `{safe_label(name)}`" for name in names[:25])
                if len(names) > 25:
                    lines.append(f"- ... {len(names) - 25} more")
        lines.append("")
    if not lines:
        return ""
    return "\n".join([
        "The public xRocket Pay OpenAPI differs from the reviewed baseline.",
        "Изменилась публичная спецификация API xRocket Pay.",
        "",
        *lines,
        "Review both environments before refreshing the baseline or releasing the SDK.",
        "Проверьте совместимость перед обновлением контрольной версии и выпуском SDK.",
        "No SDK code, payment or release was changed automatically.",
        "[Official API reference](https://docs.xrocket.exchange/api/pay/reference/pay-rest-api)",
    ])


def unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result


def fetch_all():
    current = {}
    for env, url in URLS.items():
        request = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "xrocket-sdk-api-watch/1"})
        with urllib.request.urlopen(request, timeout=20) as response:
            raw = response.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ValueError("OpenAPI document exceeds size limit")
        current[env] = snapshot(json.loads(raw, object_pairs_hook=unique_pairs))
        count = sum(k.startswith("operation ") for k in current[env])
        print(f"{env}: {count} operations, {len(current[env])} contract entries")
    return current


def matching_issue(issues, title):
    return any(i.get("title") == title and (i.get("user") or {}).get("login") == "github-actions[bot]" for i in issues)


def notify(path):
    item = json.loads(path.read_text())
    if not item["body"]:
        print("No changes; no issue created.")
        return
    title = item["title"]
    if not re.fullmatch(r"xRocket API drift [0-9a-f]{20}", title):
        raise ValueError("Invalid drift title")
    # Inspect all states so a manually closed issue is not created again.
    for page in range(1, 101):
        issues = json.loads(subprocess.check_output(
            ["gh", "api", f"repos/{{owner}}/{{repo}}/issues?state=all&per_page=100&page={page}"],
            text=True,
        ))
        if matching_issue(issues, title):
            print("This exact drift was already reported.")
            return
        if len(issues) < 100:
            break
    else:
        raise RuntimeError("Issue pagination limit reached; refusing duplicate creation")
    subprocess.run(["gh", "issue", "create", "--title", title, "--body", item["body"]], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["check", "refresh-baseline", "notify"])
    parser.add_argument("--report", type=Path, default=Path("drift-report.json"))
    args = parser.parse_args()
    if args.command == "notify":
        notify(args.report)
        return
    current = fetch_all()
    if args.command == "refresh-baseline":
        BASELINE.write_text(json.dumps(current, indent=2, sort_keys=True) + "\n")
        return
    baseline = json.loads(BASELINE.read_text())
    if set(baseline) != set(URLS) or not all(isinstance(x, dict) and x for x in baseline.values()):
        raise ValueError("Invalid reviewed baseline")
    body = report(baseline, current)
    args.report.write_text(json.dumps({"title": f"xRocket API drift {drift_id(current)}", "body": body}))
    print("Drift detected." if body else "No contract changes.")


if __name__ == "__main__":
    main()
