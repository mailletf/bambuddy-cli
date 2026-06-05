# bambuddy-cli

A terminal CLI companion for [Bambuddy](https://github.com/maziggy/bambuddy) — visualise your AMS spool assignments and manage print archives without leaving the shell.

```
  ┌── AMS SLOTS — My X1C (printer_id=1) ──────────────────────────────────┐
  │ Slot      Sw  Live type  Live color   │ Inv spool Brand          Material  Color            Rem  │
  │─────────────────────────────────────────────────────────────────────────────────────────────────│
  │ AMS0 S0   ✓   PLA        FF6600FF     │ ID=3     Bambu Lab      PLA       Orange           210g │
  │ AMS0 S1   ✓   PLA        FFFFFFFF     │ ID=1     Polymaker      PLA       White            185g │
  │ AMS0 S2   ·   PLA        —            │ —        —              —         —                  — │
  └─────────────────────────────────────────────────────────────────────────────────────────────────┘
```

## The problem this solves

Bambu Lab's **AMS Lite** does not read RFID tags. When you load a third-party spool (no RFID chip), the printer reports the slot as occupied but has no filament metadata — Bambuddy's web UI has no way to link that slot to a spool in your inventory.

This CLI works around the limitation by calling Bambuddy's assignment API directly, letting you map any inventory spool to any AMS slot by ID regardless of whether the printer can identify it automatically.

It also lets you enrich completed print records from the terminal — adding cost, notes, tags, a link to the model page, failure reason, and more — without opening the web UI.

## Requirements

- Python 3.8+
- `curl` (already installed on macOS/Linux)
- A running [Bambuddy](https://github.com/maziggy/bambuddy) instance

## Setup

```bash
git clone https://github.com/YOUR_USERNAME/bambuddy-cli
cd bambuddy-cli
cp .env.example .env
# edit .env to point at your Bambuddy server
```

`.env` example:

```
BAMBUDDY_HOST=http://192.168.1.100:8000
BAMBUDDY_PRINTER=1
```

You can also pass `--host` and `--printer` on every invocation instead.

## Usage

### AMS slots

```bash
# Show live AMS state + inventory, then prompt to assign a spool
python3 ams_tool.py

# Show state only
python3 ams_tool.py --status

# Assign spool ID 4 to AMS unit 0, slot 2
python3 ams_tool.py --assign 4 0 2
```

The slot table shows:

| Column | Meaning |
|--------|---------|
| `Sw` | Slot state: `✓` loaded, `·` present, ` ` unknown/empty |
| Live type / color | Data from live MQTT printer state |
| Inv spool | Spool assigned in Bambuddy inventory |
| Rem | Remaining filament (label weight − used) |

### Print archives

```bash
# List recent archives, then prompt to edit a field
python3 ams_tool.py --archives

# Filter by name
python3 ams_tool.py --archives --search benchy

# Show full detail for archive ID 42
python3 ams_tool.py --archive 42

# Patch a field non-interactively
python3 ams_tool.py --edit 42 cost 3.50
python3 ams_tool.py --edit 42 notes "reprinted with 0.2 layer height"
python3 ams_tool.py --edit 42 status failed
```

Editable fields: `print_name`, `cost`, `notes`, `tags`, `quantity`, `status`, `failure_reason`, `external_url`

### Global options

| Flag | Default | Description |
|------|---------|-------------|
| `--host URL` | `$BAMBUDDY_HOST` | Bambuddy server URL |
| `--printer N` | `$BAMBUDDY_PRINTER` | Printer ID |
| `--limit N` | 20 | Archives to list |
| `--search TEXT` | — | Filter archives by name |

## Why curl instead of urllib?

On macOS, Python's socket layer can hit routing issues with local network hosts (EHOSTUNREACH on IPv6). Using `curl` as a subprocess sidesteps this reliably.

## License

MIT — see [LICENSE](LICENSE).

---

> Built with [Claude Code](https://claude.ai/code)
