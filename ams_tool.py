#!/usr/bin/env python3
"""
ams_tool.py — diagnose and manage Bambuddy AMS spool assignments and print archives

Usage:
  python3 ams_tool.py                          # show AMS state, then interactive assign
  python3 ams_tool.py --status                 # show AMS state only
  python3 ams_tool.py --assign 4 0 2           # assign spool 4 → AMS 0 slot 2
  python3 ams_tool.py --archives               # list recent archives, then prompt to edit
  python3 ams_tool.py --archive 42             # show full detail for archive 42
  python3 ams_tool.py --edit 42 cost 3.50      # patch a field on an archive
  python3 ams_tool.py --host http://myserver:8000 --printer 2

Configuration (in .env or environment):
  BAMBUDDY_HOST      Bambuddy server URL  (default: http://localhost:8000)
  BAMBUDDY_PRINTER   Default printer ID   (default: 1)
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

# ── Config ────────────────────────────────────────────────────────────────────

def _load_dotenv():
    """Load key=value pairs from .env in the script's directory (if present)."""
    env_file = Path(__file__).parent / ".env"
    if not env_file.exists():
        return
    with env_file.open() as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, val = line.partition("=")
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            os.environ.setdefault(key, val)


_load_dotenv()

DEFAULT_HOST    = os.environ.get("BAMBUDDY_HOST",    "http://localhost:8000")
DEFAULT_PRINTER = int(os.environ.get("BAMBUDDY_PRINTER", "1"))


# ── HTTP helpers ──────────────────────────────────────────────────────────────

def _request(method, host, path, data=None):
    """Make an HTTP request via curl (avoids macOS Python socket routing quirks)."""
    if not shutil.which("curl"):
        print("  Error: curl not found in PATH", file=sys.stderr)
        sys.exit(1)
    url = f"{host}{path}"
    cmd = ["curl", "-sf", "--max-time", "10", "-X", method, url]
    if data is not None:
        cmd += ["-H", "Content-Type: application/json", "-d", json.dumps(data)]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            stderr = result.stderr.strip()
            try:
                detail = json.loads(result.stdout).get("detail", stderr)
            except Exception:
                detail = stderr or f"curl exit {result.returncode}"
            print(f"\n  Error: {detail}", file=sys.stderr)
            sys.exit(1)
        return json.loads(result.stdout)
    except Exception as e:
        print(f"\n  Connection error: {e}", file=sys.stderr)
        sys.exit(1)


def get(host, path):
    return _request("GET", host, path)


def post(host, path, data):
    return _request("POST", host, path, data)


# ── Colour helper ─────────────────────────────────────────────────────────────

def hex_to_ansi(rgba_hex):
    """Return an ANSI 256-colour background swatch for a hex RGBA string, or ''."""
    if not rgba_hex or len(rgba_hex) < 6:
        return ""
    try:
        r = int(rgba_hex[0:2], 16)
        g = int(rgba_hex[2:4], 16)
        b = int(rgba_hex[4:6], 16)
        ri = round(r / 255 * 5)
        gi = round(g / 255 * 5)
        bi = round(b / 255 * 5)
        code = 16 + 36 * ri + 6 * gi + bi
        return f"\033[48;5;{code}m  \033[0m"
    except Exception:
        return ""


# ── Display ───────────────────────────────────────────────────────────────────

def show_status(host, printer_id):
    printers = get(host, "/api/v1/printers/")
    printer = next((p for p in printers if p["id"] == printer_id), None)
    if not printer:
        ids = [p["id"] for p in printers]
        print(f"\n  Printer ID {printer_id} not found. Available: {ids}")
        sys.exit(1)

    assignments = get(host, f"/api/v1/inventory/assignments?printer_id={printer_id}")
    spools      = get(host, "/api/v1/inventory/spools")
    status      = get(host, f"/api/v1/printers/{printer_id}/status")

    assign_map = {(a["ams_id"], a["tray_id"]): a for a in assignments}
    spool_map  = {s["id"]: s for s in spools}

    live_slots = {}
    for ams_unit in status.get("ams", []):
        for tray in ams_unit.get("tray", []):
            live_slots[(ams_unit["id"], tray["id"])] = tray

    all_keys = sorted(set(live_slots) | set(assign_map))

    print()
    print(f"  ┌── AMS SLOTS — {printer['name']} (printer_id={printer_id}) {'─'*30}┐")
    hdr = f"  │ {'Slot':<9} {'Sw':<3} {'Live type':<10} {'Live color':<12} │ {'Inv spool':<8} {'Brand':<14} {'Material':<9} {'Color':<16} {'Rem':>6} │"
    print(hdr)
    print(f"  │{'─'*45}│{'─'*60}│")

    for key in all_keys:
        ams_id, tray_id = key
        slot_label = f"AMS{ams_id} S{tray_id}"
        tray = live_slots.get(key)
        a    = assign_map.get(key)

        if tray:
            live_type  = (tray.get("tray_type") or "—")[:10]
            live_color = (tray.get("tray_color") or "")
            swatch     = hex_to_ansi(live_color)
            live_hex   = live_color[:8] if live_color else "—"
            state      = tray.get("state")
            state_icon = "✓" if state == 3 else ("·" if state == 10 else " ")
        else:
            live_type = live_hex = "—"
            swatch = ""
            state_icon = " "

        if a and a.get("spool"):
            s   = a["spool"]
            rem = round(s.get("label_weight", 0) - s.get("weight_used", 0))
            inv = f"ID={a['spool_id']}"
            brand    = (s.get("brand") or "?")[:14]
            material = (s.get("material") or "?")[:9]
            color    = (s.get("color_name") or "?")[:16]
            rem_str  = f"{rem}g"
            inv_swatch = hex_to_ansi(s.get("rgba") or "")
        else:
            inv = brand = material = color = rem_str = "—"
            inv_swatch = ""

        live_col = f"{swatch} {live_hex:<11}"
        inv_col  = f"{inv_swatch} {color:<15}"
        print(f"  │ {slot_label:<9} {state_icon:<3} {live_type:<10} {live_col} │ {inv:<8} {brand:<14} {material:<9} {inv_col} {rem_str:>6} │")

    print(f"  └{'─'*45}┴{'─'*60}┘")
    print(f"    Sw = slot state: ✓=loaded  ·=present  space=unknown/empty")

    print()
    print(f"  ┌── INVENTORY SPOOLS {'─'*59}┐")
    hdr2 = f"  │ {'ID':<4} {'Sw':<3} {'Brand':<20} {'Material':<10} {'Color':<20} {'Remaining':>9} {'Archived':<8} │"
    print(hdr2)
    print(f"  │{'─'*79}│")

    for s in sorted(spools, key=lambda x: x["id"]):
        rem      = round(s.get("label_weight", 0) - s.get("weight_used", 0))
        archived = "yes" if s.get("archived_at") else ""
        swatch   = hex_to_ansi(s.get("rgba") or "")
        print(f"  │ {s['id']:<4} {swatch}  {s.get('brand','?'):<20} {s.get('material','?'):<10} {s.get('color_name','?'):<20} {rem:>8}g {archived:<8} │")

    print(f"  └{'─'*79}┘")
    print()


# ── Assign ────────────────────────────────────────────────────────────────────

def do_assign(host, spool_id, printer_id, ams_id, tray_id):
    result = post(host, "/api/v1/inventory/assignments", {
        "spool_id":   spool_id,
        "printer_id": printer_id,
        "ams_id":     ams_id,
        "tray_id":    tray_id,
    })
    s          = result.get("spool") or {}
    configured = result.get("configured", False)
    name       = f"{s.get('brand','?')} {s.get('material','?')} {s.get('color_name','?')}"
    print(f"\n  ✓  Spool ID={spool_id} ({name})  →  AMS{ams_id} Slot {tray_id}")
    if configured:
        print(f"  ✓  Slot auto-configured on printer via MQTT")
    print()


# ── Interactive ───────────────────────────────────────────────────────────────

def interactive(host, printer_id):
    show_status(host, printer_id)
    print("  Assign a spool?  Enter: spool_id ams_id tray_id   (e.g. '4 0 2')  or Enter to quit.")
    try:
        line = input("  > ").strip()
    except (KeyboardInterrupt, EOFError):
        print()
        return
    if not line:
        return
    parts = line.split()
    if len(parts) != 3:
        print("  Need exactly 3 values: spool_id ams_id tray_id")
        sys.exit(1)
    try:
        spool_id, ams_id, tray_id = int(parts[0]), int(parts[1]), int(parts[2])
    except ValueError:
        print("  All values must be integers.")
        sys.exit(1)
    do_assign(host, spool_id, printer_id, ams_id, tray_id)


# ── Archives ──────────────────────────────────────────────────────────────────

ARCHIVE_EDITABLE = {
    "print_name":      ("str",   "Display name of the print"),
    "cost":            ("float", "Total cost (your currency)"),
    "notes":           ("str",   "Free-text notes"),
    "tags":            ("str",   "Comma-separated tags"),
    "quantity":        ("int",   "Number of items printed"),
    "status":          ("str",   "Print status (e.g. 'success', 'failed')"),
    "failure_reason":  ("str",   "Reason for failure"),
    "external_url":    ("str",   "Link to Printables / Thingiverse / etc."),
}


def _fmt_duration(secs):
    if not secs:
        return "—"
    h, m = divmod(int(secs) // 60, 60)
    return f"{h}h{m:02d}m" if h else f"{m}m"


def show_archives(host, limit, search):
    params = f"limit={limit}"
    if search:
        params += f"&search={search}"
    archives = get(host, f"/api/v1/archives/?{params}")
    if not archives:
        print("  No archives found.")
        return

    print()
    print(f"  ┌── PRINT ARCHIVES {'─'*60}┐")
    hdr = f"  │ {'ID':<5} {'Name':<30} {'Status':<9} {'Time':<8} {'Grams':>6} {'Cost':>7} │"
    print(hdr)
    print(f"  │{'─'*77}│")
    for a in archives:
        name     = (a.get("print_name") or a.get("filename") or "—")[:30]
        status   = (a.get("status") or "—")[:9]
        duration = _fmt_duration(a.get("actual_time_seconds") or a.get("print_time_seconds"))
        grams    = f"{a['filament_used_grams']:.1f}g" if a.get("filament_used_grams") is not None else "—"
        cost     = f"${a['cost']:.2f}" if a.get("cost") is not None else "—"
        print(f"  │ {a['id']:<5} {name:<30} {status:<9} {duration:<8} {grams:>6} {cost:>7} │")
    print(f"  └{'─'*77}┘")
    print()


def show_archive_detail(host, archive_id):
    a = get(host, f"/api/v1/archives/{archive_id}")
    print()
    print(f"  Archive ID={archive_id}")
    print(f"  {'─'*50}")
    fields = [
        ("print_name",       a.get("print_name")),
        ("status",           a.get("status")),
        ("cost",             a.get("cost")),
        ("notes",            a.get("notes")),
        ("tags",             a.get("tags")),
        ("quantity",         a.get("quantity")),
        ("failure_reason",   a.get("failure_reason")),
        ("external_url",     a.get("external_url")),
        ("filament_used_grams", a.get("filament_used_grams")),
        ("filament_type",    a.get("filament_type")),
        ("started_at",       a.get("started_at")),
        ("completed_at",     a.get("completed_at")),
    ]
    for k, v in fields:
        print(f"  {k:<22} {v}")
    print()
    return a


def patch_archive(host, archive_id, field, raw_value):
    _, type_hint, _ = (None, *ARCHIVE_EDITABLE.get(field, ("str", "")))
    try:
        if type_hint == "int":
            value = int(raw_value)
        elif type_hint == "float":
            value = float(raw_value)
        else:
            value = raw_value
    except ValueError:
        print(f"  Error: '{raw_value}' is not a valid {type_hint}.", file=sys.stderr)
        sys.exit(1)

    result = _request("PATCH", host, f"/api/v1/archives/{archive_id}", {field: value})
    updated = result.get(field)
    print(f"\n  ✓  Archive ID={archive_id}  {field} = {updated!r}\n")


def interactive_archives(host, limit, search):
    show_archives(host, limit, search)

    print("  Edit a field?  Enter: archive_id field value   (or Enter to quit)")
    print(f"  Editable fields: {', '.join(ARCHIVE_EDITABLE)}")
    print()
    try:
        line = input("  > ").strip()
    except (KeyboardInterrupt, EOFError):
        print()
        return
    if not line:
        return
    parts = line.split(maxsplit=2)
    if len(parts) != 3:
        print("  Need: archive_id field value")
        sys.exit(1)
    archive_id_str, field, raw_value = parts
    try:
        archive_id = int(archive_id_str)
    except ValueError:
        print("  archive_id must be an integer.")
        sys.exit(1)
    if field not in ARCHIVE_EDITABLE:
        print(f"  Unknown field '{field}'. Editable: {', '.join(ARCHIVE_EDITABLE)}")
        sys.exit(1)
    patch_archive(host, archive_id, field, raw_value)


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="Bambuddy CLI — manage AMS spool assignments and print archives",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
AMS assignment examples:
  python3 ams_tool.py                          show AMS state, then prompt to assign
  python3 ams_tool.py --status                 show AMS state only
  python3 ams_tool.py --assign 4 0 2           assign spool 4 → AMS 0 slot 2

Archive examples:
  python3 ams_tool.py --archives               list recent archives, then prompt to edit
  python3 ams_tool.py --archives --search cup  filter by name
  python3 ams_tool.py --archive 42             show full detail for archive 42
  python3 ams_tool.py --edit 42 cost 3.50      set cost on archive 42
  python3 ams_tool.py --edit 42 notes "reprinted with 0.2 layer"

  Editable fields: print_name, cost, notes, tags, quantity, status,
                   failure_reason, external_url

Global options:
  --host http://myserver:8000    override BAMBUDDY_HOST
  --printer 2                    override BAMBUDDY_PRINTER

Configuration (.env or environment variables):
  BAMBUDDY_HOST      Bambuddy server URL  (default: http://localhost:8000)
  BAMBUDDY_PRINTER   Default printer ID   (default: 1)
        """,
    )
    parser.add_argument("--host",    default=DEFAULT_HOST,    help=f"Bambuddy URL (default: {DEFAULT_HOST})")
    parser.add_argument("--printer", default=DEFAULT_PRINTER, type=int, help=f"Printer ID (default: {DEFAULT_PRINTER})")

    # AMS
    parser.add_argument("--status",  action="store_true", help="Show AMS slot state and exit")
    parser.add_argument("--assign",  nargs=3, metavar=("SPOOL_ID", "AMS_ID", "TRAY_ID"), type=int,
                        help="Assign a spool to a slot")

    # Archives
    parser.add_argument("--archives", action="store_true", help="List recent archives, then prompt to edit")
    parser.add_argument("--archive",  type=int, metavar="ID", help="Show full detail for one archive")
    parser.add_argument("--edit",     nargs=3,  metavar=("ID", "FIELD", "VALUE"),
                        help="Patch a single field on an archive non-interactively")
    parser.add_argument("--limit",    type=int, default=20, help="Number of archives to list (default: 20)")
    parser.add_argument("--search",   type=str, default="",  help="Filter archives by name")

    args = parser.parse_args()

    if args.assign:
        spool_id, ams_id, tray_id = args.assign
        do_assign(args.host, spool_id, args.printer, ams_id, tray_id)
    elif args.status:
        show_status(args.host, args.printer)
    elif args.edit:
        archive_id_str, field, raw_value = args.edit
        if field not in ARCHIVE_EDITABLE:
            print(f"  Unknown field '{field}'. Editable: {', '.join(ARCHIVE_EDITABLE)}")
            sys.exit(1)
        patch_archive(args.host, int(archive_id_str), field, raw_value)
    elif args.archive:
        show_archive_detail(args.host, args.archive)
    elif args.archives:
        interactive_archives(args.host, args.limit, args.search)
    else:
        interactive(args.host, args.printer)


if __name__ == "__main__":
    main()
