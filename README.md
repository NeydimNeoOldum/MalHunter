# MalHunter

> *Fear the Old Malware.*

**MalHunter** is a Windows desktop tool for **dynamic (behavioral) malware analysis**. You run it inside an isolated analysis VM, detonate a sample, and watch — in real time — the system-level side effects malware typically produces: new processes, services, scheduled tasks, registry persistence, file/temp activity, and network connections.


> ⚠️ **Use only in a disposable, isolated VM** (no shared folders, no production network). MalHunter *observes* behavior — it does not contain or remove malware.

---

## Features — the seven "Hunters"

| Hunter | What it detects | How |
|--------|-----------------|-----|
| **Process Hunter** | Processes created / terminated | diffs `psutil` snapshots |
| **Service Hunter** | Services added / removed | polls `HKLM\SYSTEM\CurrentControlSet\Services` |
| **Registry Hunter** | Changes to persistence / autorun keys | polls a curated set of Run/RunOnce/Winlogon/IFEO keys |
| **Schedule Hunter** | Scheduled tasks added / removed (with the command they run) | Task Scheduler COM API |
| **File Hunter** | File create/modify/rename/delete across all fixed drives; flags ransomware extensions & ransom-note names | `ReadDirectoryChangesW` (overlapped I/O) |
| **Temp File Hunter** | File activity in `%TEMP%`, `%APPDATA%`, Documents, Downloads | `ReadDirectoryChangesW` (overlapped I/O) |
| **Network Hunter** | New / closed TCP & UDP connections | diffs `netstat -ano` |

The Registry Hunter intentionally watches only common **persistence/autorun** locations (not the entire registry) so the UI stays responsive.

---

## Requirements

- **Windows 10 / 11**
- **Python 3.10+** (developed on 3.12)
- Python packages:

```bash
pip install customtkinter pillow psutil pywin32
```

> `winreg`, `ctypes`, `socket`, `subprocess`, `threading`, `queue` are part of the standard library. The Task Scheduler integration uses `win32com` / `pythoncom`, which ship with **pywin32**.

---

## Running

```bash
python main.py
```

This opens the MalHunter dashboard. Click any hunter in the sidebar (or a card on the dashboard) to open its panel. Click the **MalHunter** logo at the top to return to the dashboard.

### Start / Stop monitoring

Monitoring is controlled by the **Start Monitoring** button in the sidebar:

- When the status light is **red ("Monitoring Inactive")**, nothing is being watched.
- Press **Start Monitoring** (light turns **green**) and the hunter **currently on screen** begins watching.
- Switching to another panel while monitoring is on automatically moves monitoring to the new panel.
- Press **Stop Monitoring** to stop.

> Monitoring follows the **panel you are viewing** — only its output is shown, so MalHunter doesn't waste resources running all seven hunters at once for output you can't see. To watch a different signal, open that panel.

---

## Administrator privileges

Most hunters work as a normal user. A few need an **elevated** session for full coverage:

| Hunter | Needs admin? |
|--------|--------------|
| Process, Network, Temp File, Schedule, Registry (HKCU) | No |
| Service (writes/reads under `HKLM\...\Services`) | Recommended / required |
| File (system drive roots) | Some paths require elevation |

To run elevated: open an **Administrator** terminal and launch `python main.py` from there.

---

## Testing the hunters

Seven scripts simulate **benign** activity — one per hunter — so you can verify detection without real malware. They create only harmless artifacts and clean up after themselves.

**Workflow for each test:** open the matching panel → click **Start Monitoring** → run the test.

| Script | Hunter to open | Simulates | Admin? |
|--------|----------------|-----------|--------|
| `test1.py` | Process Hunter | Launches & terminates Notepad | No |
| `test2.py` | Service Hunter | Creates & removes a dummy service key | **Yes** |
| `test3.py` | Registry Hunter | Adds/modifies/removes a logon-autorun value (`HKCU\...\Run`) | No |
| `test4.py` | Schedule Hunter | Creates & deletes a scheduled task (~15s) | No |
| `test5.py` | File Hunter | Ransomware-style file activity, fake `.encrypted` renames, ransom notes | No |
| `test6.py` | Temp File Hunter | Create/modify/rename/delete in `%TEMP%` and `%APPDATA%` | No |
| `test7.py` | Network Hunter | Outbound TCP connection to a public host | No |

Example:

```bash
python test1.py     # with Process Hunter open and monitoring started
```

> The tests target the exact locations each hunter watches (e.g. test3 writes to a real autorun key, not an arbitrary one), so a "nothing detected" result means the panel/monitoring wasn't active — not that the hunter failed.

---

## Project structure

```
malhunter/
├── main.py              # GUI application (CustomTkinter) — start here
├── process_hunter.py    # Process monitor
├── servis_hunter.py     # Service monitor
├── regi_hunter.py       # Registry persistence monitor
├── schedule_hunter.py   # Scheduled-task monitor (Task Scheduler COM)
├── file_hunter.py       # Fixed-drive file monitor
├── tempfile_hunter.py   # TEMP/APPDATA/Documents/Downloads monitor
├── net_hunter.py        # Network connection monitor
├── malwaremon.py        # Standalone, single-file version (plain Tkinter)
├── test1.py … test7.py  # One benign test per hunter
├── version1/            # Original code backups (pre-fixes)
└── version2/            # Snapshot before the Start/Stop rework
```

### Hunter module contract

Every hunter exposes the same interface so `main.py` can drive them uniformly:

- `create_ui(parent_frame, colors)` — build the panel UI; returns a cleanup function.
- `start()` — begin monitoring (spawn watchers / take a baseline).
- `stop()` — stop monitoring.
- `monitor()` — one poll tick (used by poll-based hunters; a no-op for thread-based ones).

Thread-based hunters use **overlapped (async) I/O** and each watcher owns and closes its own handle in its own thread, with **batched, throttled GUI updates**, so high-churn directories never freeze or crash the window.

---

## Alternate version

`malwaremon.py` is a **standalone, single-file** edition (plain Tkinter) that merges all monitors into one script with file logging. It's kept for reference; the modular `main.py` app is the primary tool.

---

## Notes & limitations

- **Windows-only** (relies on Win32 APIs, the registry, and the Task Scheduler).
- File Hunter watches *all fixed drives recursively* and can be noisy on a busy system — that's expected.
- Registry Hunter reports **persistence/autorun** changes by design, not arbitrary registry writes.
- Schedule Hunter reports tasks **added/removed**, not edits to an existing task's definition.
- MalHunter is an **analysis aid**, not antivirus. Always work in a throwaway VM.
