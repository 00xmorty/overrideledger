#!/usr/bin/env python3
"""overrideledger — read-only audit of macOS control-indicator authorization records.

Reads (never writes) the property-list domains that macOS uses to remember which
bundles are allowed to drive the "System & App Protection Override" indicator and
whether that indicator was suppressed. Prints MEASURED / NOT_MEASURED per source,
plus optional snapshot save and snapshot diff.

Safety: read-only, no sudo, no network, no telemetry, no privilege escalation.
"""

import argparse
import datetime
import json
import plistlib
import platform
import subprocess
import sys

LIVEACT = "com.apple.liveactivitiesd"
RECORDS_KEY = "AppAuthorizationRecords"
STATUS_ITEM_DOMAIN = "com.apple.accessibility.AXVisualSupportAgent"
SCHEMA = 1

EXIT_OK, EXIT_SUPPRESSED, EXIT_NOT_MEASURED, EXIT_USAGE = 0, 2, 3, 4


def export_domain(domain, current_host=False):
    """Export a defaults domain to bytes via `defaults export` (read-only)."""
    cmd = ["defaults"] + (["-currentHost"] if current_host else []) + ["export", domain, "-"]
    try:
        proc = subprocess.run(cmd, capture_output=True, timeout=20)
    except (OSError, subprocess.SubprocessError) as exc:
        return None, f"defaults export failed to run ({type(exc).__name__})"
    if proc.returncode != 0 or not proc.stdout.strip():
        return None, f"domain {domain} not readable in this context"
    try:
        return plistlib.loads(proc.stdout), None
    except Exception as exc:  # malformed plist
        return None, f"domain {domain} returned unparsable plist ({type(exc).__name__})"


def read_records(data):
    """Extract AppAuthorizationRecords. Returns (records_dict_or_None, reason)."""
    if data is None:
        return None, "domain unreadable"
    if RECORDS_KEY not in data:
        return None, f"key {RECORDS_KEY} absent on this macOS build"
    raw = data.get(RECORDS_KEY)
    if not isinstance(raw, dict):
        return None, f"key {RECORDS_KEY} is {type(raw).__name__}, expected dict"
    out = {}
    for bundle, value in raw.items():
        if isinstance(value, bool):
            out[str(bundle)] = int(value)
        elif isinstance(value, int):
            out[str(bundle)] = value
        else:
            out[str(bundle)] = str(value)
    return out, None


def verdict(value):
    if value == 0:
        return "SUPPRESSED"
    if value == 1:
        return "ACTIVE"
    return "UNKNOWN"


def status_items(data):
    """Collect NSStatusItem Visible* keys from the currentHost accessibility domain."""
    if not isinstance(data, dict):
        return None, "domain unreadable"
    keys = {k: v for k, v in data.items() if isinstance(k, str) and k.startswith("NSStatusItem")}
    if not keys:
        return None, "no NSStatusItem keys present"
    return {k: (v if isinstance(v, (bool, int, str)) else str(v)) for k, v in sorted(keys.items())}, None


def build_snapshot(live_data, live_err, host_data, host_err, offline=False):
    records, records_err = read_records(live_data)
    known = live_data.get("KnownClients") if isinstance(live_data, dict) else None
    last_event = live_data.get("LastAuthorizationStatusEventDate") if isinstance(live_data, dict) else None
    if isinstance(last_event, datetime.datetime):
        last_event = last_event.replace(tzinfo=datetime.timezone.utc).isoformat().replace("+00:00", "Z")

    items, items_err = status_items(host_data)
    os_ver = "unknown"
    if not offline:
        os_ver = platform.mac_ver()[0] or "unknown"

    return {
        "tool": "overrideledger",
        "schema": SCHEMA,
        "captured_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "mode": "offline-fixture" if offline else "live",
        "host": {
            "os": os_ver,
            "machine": platform.machine() if not offline else "fixture",
        },
        "liveactivities": {
            "domain": LIVEACT,
            "measured": records is not None,
            "reason": records_err,
            "records": records or {},
            "known_clients": [str(c) for c in (known or []) if isinstance(c, (str, int, float))],
            "last_authorization_event": last_event,
        },
        "status_items": {
            "domain": STATUS_ITEM_DOMAIN,
            "measured": items is not None,
            "reason": items_err or host_err,
            "keys": items or {},
        },
    }


def render(snap):
    lines = []
    host = snap["host"]
    lines.append("OverrideLedger — macOS control-indicator authorization audit")
    lines.append(f"Host: macOS {host['os']}   Mode: {snap['mode']}   Captured: {snap['captured_at']}")
    lines.append("")

    live = snap["liveactivities"]
    if live["measured"]:
        recs = live["records"]
        suppressed = sorted(b for b, v in recs.items() if verdict(v) == "SUPPRESSED")
        lines.append(f"MEASURED  {live['domain']} → {RECORDS_KEY}")
        lines.append(f"  records: {len(recs)}   suppressed: {len(suppressed)}")
        for bundle in sorted(recs):
            lines.append(f"  [{verdict(recs[bundle]):<10}] {bundle} = {recs[bundle]}")
        if live["known_clients"]:
            lines.append(f"  known clients ({len(live['known_clients'])}): {', '.join(live['known_clients'])}")
        if live["last_authorization_event"]:
            lines.append(f"  last authorization event: {live['last_authorization_event']}")
    else:
        lines.append(f"NOT_MEASURED  {live['domain']} → {RECORDS_KEY}")
        lines.append(f"  reason: {live['reason']}")
        if live["known_clients"]:
            lines.append(f"  observed instead — known clients ({len(live['known_clients'])}): "
                         f"{', '.join(live['known_clients'])}")
        if live["last_authorization_event"]:
            lines.append(f"  observed instead — last authorization event: {live['last_authorization_event']}")
        lines.append("  no record is reported as absent-suppression; absence is not evidence of no permission")

    lines.append("")
    host_items = snap["status_items"]
    if host_items["measured"]:
        lines.append(f"MEASURED  {host_items['domain']} → NSStatusItem keys ({len(host_items['keys'])})")
        for key, value in host_items["keys"].items():
            lines.append(f"  {key} = {json.dumps(value) if not isinstance(value, str) else value}")
    else:
        lines.append(f"NOT_MEASURED  {host_items['domain']} → NSStatusItem keys")
        lines.append(f"  reason: {host_items['reason']}")

    lines.append("")
    lines.append("Limits: per-app scope, Ask First / At Any Time and TCC grants are NOT in this data;")
    lines.append("they live in TCC and System Settings and are not read by this tool. Absence of a")
    lines.append(f"record on a pre-27.3 build means the {RECORDS_KEY} key does not exist there.")
    lines.append("This tool never writes, resets or notifies. Verify on the machine you care about.")
    return "\n".join(lines)


def render_diff(old, new):
    lines = [f"OverrideLedger snapshot diff: {old['captured_at']} → {new['captured_at']}"]
    lines.append(f"Host: macOS {old['host']['os']} → {new['host']['os']}")
    changes = 0
    for section, field in (("liveactivities", "records"), ("status_items", "keys")):
        a = old.get(section, {}).get(field, {}) or {}
        b = new.get(section, {}).get(field, {}) or {}
        if not (old.get(section, {}).get("measured") and new.get(section, {}).get("measured")):
            lines.append(f"{section}: not comparable ({old.get(section, {}).get('reason')} / "
                         f"{new.get(section, {}).get('reason')})")
            continue
        for key in sorted(set(a) | set(b)):
            if key not in a:
                lines.append(f"  + {section}.{key} = {b[key]} ({verdict(b[key])})")
                changes += 1
            elif key not in b:
                lines.append(f"  - {section}.{key} (was {a[key]})")
                changes += 1
            elif a[key] != b[key]:
                lines.append(f"  ~ {section}.{key}: {a[key]} → {b[key]} ({verdict(b[key])})")
                changes += 1
    if not changes:
        lines.append("  no change in measured records")
    live_new = new.get("liveactivities", {})
    if live_new.get("last_authorization_event") != old.get("liveactivities", {}).get("last_authorization_event"):
        lines.append(f"  ~ last_authorization_event: "
                     f"{old.get('liveactivities', {}).get('last_authorization_event')} → "
                     f"{live_new.get('last_authorization_event')}")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="overrideledger",
        description="Read-only audit of macOS control-indicator authorization records.")
    parser.add_argument("--json", action="store_true", help="print the snapshot as JSON")
    parser.add_argument("--input", metavar="PLIST",
                        help="offline mode: read an exported com.apple.liveactivitiesd plist instead of the live domain")
    parser.add_argument("--save", metavar="PATH", help="write the snapshot JSON to PATH")
    parser.add_argument("--diff", nargs=2, metavar=("OLD", "NEW"), help="diff two saved snapshots")
    args = parser.parse_args(argv)

    if args.diff:
        try:
            old = json.load(open(args.diff[0], encoding="utf-8"))
            new = json.load(open(args.diff[1], encoding="utf-8"))
            for snap in (old, new):
                if snap.get("tool") != "overrideledger":
                    raise ValueError("not an overrideledger snapshot")
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            print(f"overrideledger: cannot diff snapshots: {exc}", file=sys.stderr)
            return EXIT_USAGE
        print(render_diff(old, new))
        return EXIT_OK

    if args.input:
        try:
            with open(args.input, "rb") as handle:
                live_data, live_err = plistlib.load(handle), None
        except OSError as exc:
            print(f"overrideledger: cannot read fixture: {exc}", file=sys.stderr)
            return EXIT_USAGE
        except Exception:
            live_data, live_err = None, "fixture is not a parsable plist"
        host_data, host_err, offline = None, "not read in offline mode", True
    else:
        live_data, live_err = export_domain(LIVEACT)
        host_data, host_err = export_domain(STATUS_ITEM_DOMAIN, current_host=True)
        offline = False

    snap = build_snapshot(live_data, live_err, host_data, host_err, offline=offline)
    print(json.dumps(snap, indent=2, sort_keys=True) if args.json else render(snap))

    if args.save:
        try:
            with open(args.save, "w", encoding="utf-8") as handle:
                json.dump(snap, handle, indent=2, sort_keys=True)
            if not args.json:
                print(f"\nsnapshot saved: {args.save}")
        except OSError as exc:
            print(f"overrideledger: cannot save snapshot: {exc}", file=sys.stderr)
            return EXIT_USAGE

    live = snap["liveactivities"]
    if not live["measured"]:
        return EXIT_NOT_MEASURED
    if any(verdict(v) == "SUPPRESSED" for v in live["records"].values()):
        return EXIT_SUPPRESSED
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
