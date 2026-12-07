"""Egress canary function: checks whether HTTPS connections can leave the firewall for the internet.

This function runs inside the its-mgmt-vpc, so its traffic takes the same route as the project VPCs:
Transit Gateway, active firewall, NAT, Internet Gateway. It opens a TCP connection to each target on
port 443 and logs one summary line. CloudWatch metric filters turn that line into a metric, and an alarm
watches the metric. Logging does not use the VPC network path, so the result is recorded even when the
firewall is dropping all internet traffic.
"""

import os
import socket
import time
from datetime import datetime, timezone
from uuid import uuid4

CONNECT_TIMEOUT_SECONDS = 5
DEFAULT_PORT = 443


def log(level, run_id, message):
    """Write one log line in the standard ARL format.

    Args:
        level: Severity label, for example INFO or WARN.
        run_id: Short identifier that ties together all lines from one invocation.
        message: Text to log.
    """
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{timestamp}] [{level:<5}] [{run_id}] {message}")


def parse_targets(text):
    """Turn the TARGETS setting into a list of targets.

    Args:
        text: Comma-separated name=host pairs, for example "aws-sts=sts.us-gov-west-1.amazonaws.com".

    Returns:
        A list of dictionaries, each with name and host.

    Raises:
        ValueError: If the text is empty or an entry is not in name=host form.
    """
    targets = []
    for entry in text.split(","):
        entry = entry.strip()
        if not entry:
            continue
        name, separator, host = entry.partition("=")
        if not separator or not name.strip() or not host.strip():
            raise ValueError(f"Target '{entry}' is not in name=host form.")
        targets.append({"name": name.strip(), "host": host.strip()})
    if not targets:
        raise ValueError("No targets were configured.")
    return targets


def check_tcp(host, port, timeout_seconds=CONNECT_TIMEOUT_SECONDS):
    """Try to open a TCP connection and report whether it succeeded.

    Args:
        host: IP address or host name to connect to. Names are resolved through the VPC resolver.
        port: TCP port number.
        timeout_seconds: How long to wait before giving up.

    Returns:
        A dictionary with keys reachable (bool), detail (str), and elapsed_ms (int).
    """
    started = time.monotonic()
    try:
        with socket.create_connection((host, port), timeout=timeout_seconds):
            reachable, detail = True, "connected"
    except OSError as error:
        reachable, detail = False, f"{type(error).__name__}: {error}"
    elapsed_ms = int((time.monotonic() - started) * 1000)
    return {"reachable": reachable, "detail": detail, "elapsed_ms": elapsed_ms}


def summarize(results):
    """Decide whether the internet path counts as working.

    The path counts as working when at least one target answered. One target failing alone is more
    likely to be that target's problem than the firewall's.

    Args:
        results: List of check_tcp result dictionaries.

    Returns:
        A dictionary with any_reachable (bool), reachable (int), and total (int).
    """
    reachable = sum(1 for result in results if result["reachable"])
    return {"any_reachable": reachable > 0, "reachable": reachable, "total": len(results)}


def handler(event, context):
    """Lambda entry point. Probe every configured target and log one summary line.

    Args:
        event: EventBridge schedule event. Not used.
        context: Lambda context object. Not used.

    Returns:
        The summary dictionary from summarize.
    """
    run_id = uuid4().hex[:6].upper()
    port = int(os.environ.get("TARGET_PORT", DEFAULT_PORT))
    results = []
    for target in parse_targets(os.environ["TARGETS"]):
        outcome = check_tcp(target["host"], port)
        level = "INFO" if outcome["reachable"] else "WARN"
        log(level, run_id, f"Probed an internet target. Name={target['name']} Host={target['host']} Port={port} "
                           f"Result={'connected' if outcome['reachable'] else 'failed'} "
                           f"Detail={outcome['detail']} ElapsedMs={outcome['elapsed_ms']}")
        results.append(outcome)
    summary = summarize(results)
    level = "INFO" if summary["any_reachable"] else "ERROR"
    log(level, run_id, f"Egress canary finished. AnyReachable={summary['any_reachable']} "
                       f"Reachable={summary['reachable']} Total={summary['total']}")
    return summary
