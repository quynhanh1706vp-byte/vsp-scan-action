#!/usr/bin/env python3
"""VSP GitHub Action — trigger scan, poll status, enforce gate, post comment"""
import os, sys, json, time, urllib.request, urllib.error

# ── Config from env ────────────────────────────────────────
VSP_URL    = os.environ["VSP_URL"].rstrip("/")
API_KEY    = os.environ["VSP_API_KEY"]
SRC        = os.environ.get("VSP_SRC", ".")
PROFILE    = os.environ.get("VSP_PROFILE", "FAST")
FAIL_ON    = os.environ.get("VSP_FAIL_ON", "FAIL").upper()
TIMEOUT    = int(os.environ.get("VSP_TIMEOUT", "30")) * 60
DO_COMMENT = os.environ.get("VSP_COMMENT", "true").lower() == "true"
GH_TOKEN   = os.environ.get("GITHUB_TOKEN", "")
GH_REPO    = os.environ.get("GITHUB_REPOSITORY", "")
GH_PR      = os.environ.get("GITHUB_REF", "").replace("refs/pull/","").replace("/merge","")
OUTPUT_FILE= os.environ.get("GITHUB_OUTPUT", "/tmp/vsp_output.txt")
STEP_SUMMARY = os.environ.get("GITHUB_STEP_SUMMARY", "/tmp/vsp_summary.md")

HEADERS = {
    "X-VSP-API-Key":  API_KEY,
    "Content-Type":   "application/json",
    "User-Agent":     "VSP-GitHub-Action/1.0",
}

def log(msg, level="INFO"):
    prefix = {"INFO":"ℹ️","OK":"✅","WARN":"⚠️","FAIL":"❌","RUN":"🔍"}.get(level,"  ")
    print(f"{prefix} {msg}", flush=True)

def api(method, path, body=None):
    url  = f"{VSP_URL}{path}"
    data = json.dumps(body).encode() if body else None
    req  = urllib.request.Request(url, data=data, headers=HEADERS, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read()), r.status
    except urllib.error.HTTPError as e:
        return json.loads(e.read() or b'{}'), e.code
    except Exception as ex:
        return {"ok": False, "error": str(ex)}, 0

def set_output(key, value):
    with open(OUTPUT_FILE, "a") as f:
        f.write(f"{key}={value}\n")

def write_summary(gate, grade, score, total, summary, rid, report_url):
    emoji = {"PASS":"✅","WARN":"⚠️","FAIL":"❌"}.get(gate,"❓")
    grade_color = {"A":"🟢","B":"🟢","C":"🟡","D":"🟠","F":"🔴"}.get(grade,"⚪")
    md = f"""## {emoji} VSP Security Scan Results

| Metric | Value |
|--------|-------|
| **Gate** | {emoji} {gate} |
| **Grade** | {grade_color} {grade} |
| **Score** | {score}/100 |
| **Total Findings** | {total} |
| **Run ID** | `{rid[-20:] if rid else 'N/A'}` |

### Findings Breakdown
| Severity | Count |
|----------|-------|
| 🔴 Critical | {summary.get('CRITICAL', 0)} |
| 🟠 High | {summary.get('HIGH', 0)} |
| 🟡 Medium | {summary.get('MEDIUM', 0)} |
| 🟢 Low | {summary.get('LOW', 0)} |
| ℹ️ Info | {summary.get('INFO', 0)} |

"""
    if report_url:
        md += f"📄 [View Full Report]({report_url})\n"
    if gate == "FAIL":
        md += "\n> ⛔ Pipeline blocked — security gate FAIL\n"
    elif gate == "WARN":
        md += "\n> ⚠️ Security issues detected — review recommended\n"
    with open(STEP_SUMMARY, "w") as f:
        f.write(md)
    return md

def post_pr_comment(md):
    if not GH_TOKEN or not GH_REPO or not GH_PR.isdigit():
        log("Skip PR comment — no token/repo/PR number", "WARN")
        return
    url  = f"https://api.github.com/repos/{GH_REPO}/issues/{GH_PR}/comments"
    body = json.dumps({"body": md}).encode()
    hdrs = {"Authorization": f"token {GH_TOKEN}",
            "Content-Type": "application/json",
            "User-Agent": "VSP-GitHub-Action/1.0"}
    req = urllib.request.Request(url, data=body, headers=hdrs, method="POST")
    try:
        urllib.request.urlopen(req, timeout=10)
        log("PR comment posted", "OK")
    except Exception as e:
        log(f"PR comment failed: {e}", "WARN")

# ── Main ───────────────────────────────────────────────────
def main():
    log(f"VSP Security Scan starting", "RUN")
    log(f"Profile={PROFILE} Src={SRC} FailOn={FAIL_ON}")

    # 1. Verify connection
    health, code = api("GET", "/healthz")
    if code != 200:
        log(f"Cannot reach VSP gateway: {VSP_URL} ({code})", "FAIL")
        sys.exit(2)
    log(f"Connected to {VSP_URL}", "OK")

    # 2. Trigger scan
    payload = {"src": SRC, "profile": PROFILE, "mode": "SAST",
               "notes": f"GitHub Action — {GH_REPO}"}
    result, code = api("POST", "/api/vsp/run_trigger_v1", payload)
    if code not in (200, 202):
        log(f"Trigger failed: {code} {result}", "FAIL")
        sys.exit(2)
    rid = result.get("rid") or result.get("run_id","")
    log(f"Scan triggered — RID={rid[-20:] if rid else 'N/A'}", "OK")

    # 3. Poll status
    log(f"Polling status (timeout={TIMEOUT//60}m)...")
    deadline = time.time() + TIMEOUT
    poll_interval = 15
    status = "QUEUED"
    while time.time() < deadline:
        st, _ = api("GET", "/api/vsp/run_status_latest_v1")
        status    = st.get("status", "UNKNOWN")
        tools_done= st.get("tools_done", 0)
        tools_total=st.get("tools_total", 8)
        log(f"  status={status} tools={tools_done}/{tools_total}")
        if status in ("DONE", "FAILED", "ERROR"):
            break
        time.sleep(poll_interval)
        poll_interval = min(poll_interval * 1.5, 60)
    else:
        log(f"Scan timed out after {TIMEOUT//60}m", "FAIL")
        sys.exit(2)

    # 4. Get gate result
    gate_data, _ = api("GET", "/api/vsp/gate_latest_v1")
    gate     = gate_data.get("gate", "UNKNOWN")
    grade    = gate_data.get("grade", "?")
    score    = gate_data.get("score", 0)
    total    = gate_data.get("total", 0)
    summary  = gate_data.get("summary", {})
    report_url = f"{VSP_URL}/api/vsp/reports_html_v1?rid={rid}" if rid else ""

    log(f"Gate={gate} Grade={grade} Score={score} Total={total}")

    # 5. Set outputs
    set_output("gate", gate)
    set_output("grade", grade)
    set_output("score", str(score))
    set_output("total_findings", str(total))
    set_output("report_url", report_url)
    set_output("run_id", rid)

    # 6. Write step summary
    md = write_summary(gate, grade, score, total, summary, rid, report_url)
    log("Step summary written", "OK")

    # 7. Post PR comment
    if DO_COMMENT:
        post_pr_comment(md)

    # 8. Enforce gate
    should_fail = (
        FAIL_ON == "FAIL" and gate == "FAIL" or
        FAIL_ON == "WARN" and gate in ("FAIL","WARN")
    )
    if should_fail:
        log(f"Pipeline BLOCKED — gate={gate} (fail_on={FAIL_ON})", "FAIL")
        print("\n::error::VSP Security Gate FAILED — merge blocked")
        sys.exit(1)
    elif gate == "WARN":
        log(f"Gate WARN — pipeline continues (fail_on={FAIL_ON})", "WARN")
        print("::warning::VSP Security Gate WARN — review findings")
    else:
        log(f"Gate {gate} — pipeline passes", "OK")

    log("VSP scan complete", "OK")

if __name__ == "__main__":
    main()
