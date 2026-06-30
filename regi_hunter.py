import queue
import threading
import datetime
import winreg as reg
import customtkinter as ctk

# === Globals for GUI ===
_output_text = None
_monitor_thread = None
_stop_event = threading.Event()
_event_queue = queue.Queue()
_drain_after_id = None

# Polling interval in seconds for re-snapshotting the watched keys.
POLL_INTERVAL = 2.0

# === GUI update tuning ===
# The poller runs off-thread and must not touch Tk directly; it enqueues
# lines and the GUI thread drains them in batches on a timer.
DRAIN_INTERVAL_MS = 250     # how often the GUI pulls queued lines
MAX_LINES_PER_DRAIN = 300   # cap lines inserted per drain
MAX_TEXTBOX_LINES = 2000    # trim the textbox so it never grows without bound

# Persistence / autorun registry locations commonly abused by malware.
# Watching this curated set (instead of recursively snapshotting entire
# hives) keeps each scan fast and bounded, so the UI never freezes.
WATCHED_KEYS = [
    (reg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Run",
     r"HKLM\...\CurrentVersion\Run"),
    (reg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\RunOnce",
     r"HKLM\...\CurrentVersion\RunOnce"),
    (reg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Run",
     r"HKCU\...\CurrentVersion\Run"),
    (reg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\RunOnce",
     r"HKCU\...\CurrentVersion\RunOnce"),
    (reg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon",
     r"HKLM\...\Winlogon"),
    (reg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\Explorer\Run",
     r"HKLM\...\Policies\Explorer\Run"),
    (reg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\Explorer\Run",
     r"HKCU\...\Policies\Explorer\Run"),
    (reg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager",
     r"HKLM\...\Session Manager"),
    (reg.HKEY_LOCAL_MACHINE,
     r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Image File Execution Options",
     r"HKLM\...\Image File Execution Options"),
]


def create_ui(parent_frame, colors):
    """Sets up the GUI layout in the main application."""
    # Build the UI only. Polling does not begin until start() is called.
    global _output_text, _drain_after_id

    # Drop any stale lines queued by a previous session.
    while not _event_queue.empty():
        try:
            _event_queue.get_nowait()
        except queue.Empty:
            break

    title = ctk.CTkLabel(
        parent_frame,
        text="Registry Hive Monitor",
        font=ctk.CTkFont(size=20, weight="bold"),
        text_color=colors["text_gold"]
    )
    title.grid(row=0, column=0, padx=20, pady=(20, 10), sticky="w")

    output_frame = ctk.CTkFrame(parent_frame, fg_color=colors["highlight"], corner_radius=6)
    output_frame.grid(row=1, column=0, padx=20, pady=20, sticky="nsew")
    output_frame.grid_columnconfigure(0, weight=1)
    output_frame.grid_rowconfigure(0, weight=1)

    textbox = ctk.CTkTextbox(
        output_frame,
        fg_color=colors["highlight"],
        text_color="white",
        font=ctk.CTkFont(family="Consolas", size=12),
        activate_scrollbars=True
    )
    textbox.grid(row=0, column=0, padx=10, pady=10, sticky="nsew")
    textbox.insert("1.0", "Registry Hive Monitor is ready.\n\n"
                          "Watching common persistence/autorun keys for changes...\n")
    textbox.configure(state="disabled")

    _output_text = textbox

    # Start the batched GUI drain (runs on the GUI thread).
    _drain_after_id = _output_text.after(DRAIN_INTERVAL_MS, _drain_queue)

    return lambda: _cleanup()


def start():
    """Begin polling the watched persistence keys when monitoring is on."""
    global _stop_event, _monitor_thread

    # Fresh session; stop any previous run first so start() is idempotent.
    _stop_event.set()
    _stop_event = threading.Event()
    _monitor_thread = threading.Thread(
        target=_poll_loop, args=(_stop_event,), daemon=True, name="RegistryMonitor"
    )
    _monitor_thread.start()


def stop():
    """Stop polling. The daemon poller exits on its own."""
    global _monitor_thread
    _stop_event.set()
    _monitor_thread = None


def _log_to_ui(message):
    """Queue a line for the GUI. Safe to call from the poller thread."""
    try:
        _event_queue.put_nowait(message)
    except Exception:
        pass


def _drain_queue():
    """Pull queued lines and insert them in one batch. Runs on the GUI thread.

    Tied to the panel's lifetime (not the monitoring state).
    """
    global _drain_after_id

    if not _output_text or not _output_text.winfo_exists():
        _drain_after_id = None
        return

    lines = []
    for _ in range(MAX_LINES_PER_DRAIN):
        try:
            lines.append(_event_queue.get_nowait())
        except queue.Empty:
            break

    if lines:
        try:
            _output_text.configure(state="normal")
            _output_text.insert("end", "".join(lines))

            line_count = int(float(_output_text.index("end-1c").split(".")[0]))
            if line_count > MAX_TEXTBOX_LINES:
                _output_text.delete("1.0", f"{line_count - MAX_TEXTBOX_LINES}.0")

            _output_text.see("end")
            _output_text.configure(state="disabled")
        except Exception:
            pass

    try:
        _drain_after_id = _output_text.after(DRAIN_INTERVAL_MS, _drain_queue)
    except Exception:
        _drain_after_id = None


def _fmt(value):
    """Format a registry value for display."""
    return "<binary>" if isinstance(value, bytes) else repr(value)


def _snapshot_key(hive_const, path):
    """Return (values, subkeys) for a single key.

    values  -> {value_name: data}
    subkeys -> set of immediate subkey names

    Missing or inaccessible keys yield empty results rather than raising.
    """
    values = {}
    subkeys = set()
    try:
        h = reg.OpenKey(hive_const, path, 0, reg.KEY_READ)
    except (FileNotFoundError, PermissionError, OSError):
        return values, subkeys

    try:
        i = 0
        while True:
            try:
                name, data, _ = reg.EnumValue(h, i)
                values[name] = data
                i += 1
            except OSError:
                break
        j = 0
        while True:
            try:
                subkeys.add(reg.EnumKey(h, j))
                j += 1
            except OSError:
                break
    finally:
        reg.CloseKey(h)

    return values, subkeys


def _poll_loop(stop_event):
    """Background thread: snapshot the watched keys, then diff on each poll."""
    # Establish the baseline.
    snapshots = {}
    for hive_const, path, label in WATCHED_KEYS:
        snapshots[label] = _snapshot_key(hive_const, path)
    _log_to_ui(f"Monitoring {len(WATCHED_KEYS)} persistence locations...\n")

    while not stop_event.is_set():
        # wait() lets cleanup interrupt the sleep promptly.
        if stop_event.wait(timeout=POLL_INTERVAL):
            break

        ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        for hive_const, path, label in WATCHED_KEYS:
            old_vals, old_subs = snapshots[label]
            new_vals, new_subs = _snapshot_key(hive_const, path)

            for name in set(new_vals) - set(old_vals):
                _log_to_ui(f"[{ts}] [ADDED VAL] {label}\\{name} = {_fmt(new_vals[name])}\n")
            for name in set(old_vals) - set(new_vals):
                _log_to_ui(f"[{ts}] [REMOVED VAL] {label}\\{name} was {_fmt(old_vals[name])}\n")
            for name in set(old_vals) & set(new_vals):
                if old_vals[name] != new_vals[name]:
                    _log_to_ui(f"[{ts}] [MODIFIED] {label}\\{name}: "
                               f"{_fmt(old_vals[name])} -> {_fmt(new_vals[name])}\n")

            for sk in new_subs - old_subs:
                _log_to_ui(f"[{ts}] [ADDED KEY] {label}\\{sk}\n")
            for sk in old_subs - new_subs:
                _log_to_ui(f"[{ts}] [REMOVED KEY] {label}\\{sk}\n")

            snapshots[label] = (new_vals, new_subs)


def _cleanup():
    """Clean up resources when the module is unloaded"""
    global _output_text, _drain_after_id

    # Cancel the periodic GUI drain while the widget still exists.
    if _drain_after_id is not None and _output_text is not None:
        try:
            _output_text.after_cancel(_drain_after_id)
        except Exception:
            pass
    _drain_after_id = None

    # Stop the poller for this panel. The daemon thread exits on its own.
    stop()

    # Clear the reference to the textbox.
    _output_text = None


def monitor():
    """No-op: registry watching runs in its own background thread."""
    pass
