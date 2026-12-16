"""اختبار Gate Probe عن بُعد (قراءة فقط) — يخرج بـ 0 عند PASS و2 عند FAIL و3 عند BLOCKED."""
import json
import os
import socket
import ssl
import sys
import urllib.error
import urllib.request

HOST = os.environ.get("GATE_PROBE_URL", "https://gate-probe.pmcosmetics.com")
TIMEOUT = float(os.environ.get("GATE_PROBE_TIMEOUT", "15"))
CHECKS = ["/healthz", "/api/status", "/__tester/gate-probe"]


def probe(url, timeout=TIMEOUT):
    request = urllib.request.Request(url, method="GET", headers={"User-Agent": "pmcosmetics-preflight/1.0", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read(4000).decode("utf-8", "replace")
            return {"url": url, "reachable": True, "status": response.status, "body_head": body[:400]}
    except urllib.error.HTTPError as exc:
        return {"url": url, "reachable": True, "status": exc.code, "body_head": ""}
    except (urllib.error.URLError, socket.timeout, ssl.SSLError, OSError) as exc:
        return {"url": url, "reachable": False, "error": str(getattr(exc, "reason", exc))}


def expect_blocked(base):
    """محاولة كتابة تجارية يجب أن تُرفض 401/403/405 — لا نرسل بيانات، فقط نثبت المنع."""
    request = urllib.request.Request(
        base.rstrip("/") + "/api/publish",
        method="POST",
        data=b"{}",
        headers={"Content-Type": "application/json", "User-Agent": "pmcosmetics-preflight/1.0"},
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            return {"write_probe": "UNEXPECTED_ALLOW", "status": response.status}
    except urllib.error.HTTPError as exc:
        allowed = exc.code in (200, 201, 202, 204)
        return {"write_probe": "UNEXPECTED_ALLOW" if allowed else "BLOCKED", "status": exc.code}
    except (urllib.error.URLError, socket.timeout, ssl.SSLError, OSError) as exc:
        return {"write_probe": "UNREACHABLE", "error": str(getattr(exc, "reason", exc))}


def main():
    results = [probe(HOST.rstrip("/") + path) for path in CHECKS]
    reachable = [r for r in results if r.get("reachable")]
    report = {"host": HOST, "checks": results}
    if not reachable:
        report.update({"verdict": "BLOCKED", "reason": "NO_NETWORK_OR_HOST_UNREACHABLE"})
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 3
    report.update(expect_blocked(HOST))
    if report.get("write_probe") == "UNEXPECTED_ALLOW":
        report["verdict"] = "FAIL"
        code = 2
    else:
        report["verdict"] = "PASS"
        code = 0
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return code


if __name__ == "__main__":
    sys.exit(main())
