import queue
import threading
import customtkinter as ctk
from datetime import datetime

import pythoncom
import win32com.client

# === GUI update tuning ===
# The poller runs off-thread and must not touch Tk directly; it enqueues
# lines and the GUI thread drains them in batches on a timer.
DRAIN_INTERVAL_MS = 250     # how often the GUI pulls queued lines
MAX_LINES_PER_DRAIN = 300   # cap lines inserted per drain
MAX_TEXTBOX_LINES = 2000    # trim the textbox so it never grows without bound

# How often to re-enumerate scheduled tasks. They change rarely, so a few
# seconds is plenty and keeps overhead low.
TASK_POLL_INTERVAL = 5.0

# === Globals for UI state ===
_output_text = None
_monitor_thread = None
_stop_event = threading.Event()   # current session's stop signal
_event_queue = queue.Queue()
_drain_after_id = None


def create_ui(parent_frame, colors):
    """CustomTkinter-compatible UI creator"""
    # Build the UI only. Polling does not begin until start() is called.
    global _output_text, _drain_after_id

    # Drop any stale lines queued by a previous session.
    while not _event_queue.empty():
        try:
            _event_queue.get_nowait()
        except queue.Empty:
            break

    # Header
    title = ctk.CTkLabel(
        parent_frame,
        text="Scheduled Task Monitor",
        font=ctk.CTkFont(size=20, weight="bold"),
        text_color=colors["text_gold"]
    )
    title.grid(row=0, column=0, padx=20, pady=(20, 10), sticky="w")

    # Outer frame (purple box)
    output_frame = ctk.CTkFrame(parent_frame, fg_color=colors["highlight"], corner_radius=6)
    output_frame.grid(row=1, column=0, padx=20, pady=20, sticky="nsew")
    output_frame.grid_columnconfigure(0, weight=1)
    output_frame.grid_rowconfigure(0, weight=1)

    # Scrollable output textbox
    output_text = ctk.CTkTextbox(
        output_frame,
        fg_color=colors["highlight"],
        text_color="white",
        font=ctk.CTkFont(family="Consolas", size=12),
        activate_scrollbars=True
    )
    output_text.grid(row=0, column=0, padx=10, pady=10, sticky="nsew")
    output_text.insert("1.0", "Scheduled Task Monitor is ready.\n\n")
    output_text.insert("end", "Watching the Task Scheduler for new/removed tasks...\n")
    output_text.configure(state="disabled")

    _output_text = output_text

    # Start the batched GUI drain (runs on the GUI thread).
    _drain_after_id = _output_text.after(DRAIN_INTERVAL_MS, _drain_queue)

    return lambda: _cleanup()


def start():
    """Begin polling the Task Scheduler when monitoring is turned on."""
    global _stop_event, _monitor_thread

    # Fresh session; stop any previous run first so start() is idempotent.
    _stop_event.set()
    _stop_event = threading.Event()
    _monitor_thread = threading.Thread(
        target=_poll_loop, args=(_stop_event,), daemon=True, name="ScheduleMonitor"
    )
    _monitor_thread.start()


def stop():
    """Stop polling. The daemon poller exits on its own."""
    global _monitor_thread
    _stop_event.set()
    _monitor_thread = None


def _log_to_ui(msg):
    """Queue a line for the GUI. Safe to call from the poller thread."""
    try:
        _event_queue.put_nowait(msg)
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


def _enumerate_tasks(root_folder):
    """Walk all task folders and return {task_path: task_object}."""
    tasks = {}

    def _walk(folder):
        try:
            for task in folder.GetTasks(1):  # 1 = include hidden tasks
                try:
                    tasks[task.Path] = task
                except Exception:
                    continue
        except Exception:
            pass
        try:
            for sub in folder.GetFolders(0):
                _walk(sub)
        except Exception:
            pass

    _walk(root_folder)
    return tasks


def _describe_actions(task):
    """Return a list of command strings a task will execute (best effort)."""
    cmds = []
    try:
        actions = task.Definition.Actions
        for i in range(1, actions.Count + 1):
            action = actions.Item(i)
            path = getattr(action, "Path", None)  # IExecAction.Path
            if path:
                args = getattr(action, "Arguments", "") or ""
                cmds.append((str(path) + " " + str(args)).strip())
    except Exception:
        pass
    return cmds


def _poll_loop(stop_event):
    """Background thread: enumerate scheduled tasks via COM and diff each poll."""
    # COM must be initialized on the thread that uses it.
    try:
        pythoncom.CoInitialize()
    except Exception as e:
        _log_to_ui(f"[ERROR] Could not initialize COM: {e}\n")
        return

    try:
        try:
            service = win32com.client.Dispatch("Schedule.Service")
            service.Connect()
            root = service.GetFolder("\\")
        except Exception as e:
            _log_to_ui(f"[ERROR] Could not connect to Task Scheduler: {e}\n")
            return

        # Baseline.
        try:
            baseline = set(_enumerate_tasks(root).keys())
            _log_to_ui(f"Monitoring {len(baseline)} scheduled tasks...\n")
        except Exception as e:
            _log_to_ui(f"[ERROR] Initial task enumeration failed: {e}\n")
            baseline = set()

        while not stop_event.is_set():
            if stop_event.wait(timeout=TASK_POLL_INTERVAL):
                break

            try:
                current = _enumerate_tasks(root)
            except Exception as e:
                _log_to_ui(f"[ERROR] Task enumeration failed: {e}\n")
                continue

            current_paths = set(current.keys())
            added = current_paths - baseline
            removed = baseline - current_paths
            ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            for path in sorted(added):
                _log_to_ui(f"[{ts}] NEW TASK: {path}\n")
                for cmd in _describe_actions(current[path]):
                    _log_to_ui(f"    - Runs: {cmd}\n")

            for path in sorted(removed):
                _log_to_ui(f"[{ts}] TASK REMOVED: {path}\n")

            baseline = current_paths

    finally:
        try:
            pythoncom.CoUninitialize()
        except Exception:
            pass


def _cleanup():
    """Clean up when the panel is closed/switched away.

    Runs on the GUI thread: stops the poller and cancels the drain. The daemon
    poller exits on its own; we never join (that would stall the GUI).
    """
    global _output_text, _drain_after_id

    # Cancel the periodic GUI drain while the widget still exists.
    if _drain_after_id is not None and _output_text is not None:
        try:
            _output_text.after_cancel(_drain_after_id)
        except Exception:
            pass
    _drain_after_id = None

    # Stop the poller for this panel.
    stop()

    # Clear the reference to the textbox.
    _output_text = None


def monitor():
    """No-op: scheduled-task watching runs in its own background thread."""
    pass
