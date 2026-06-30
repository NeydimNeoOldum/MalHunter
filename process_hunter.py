import psutil
from datetime import datetime
import customtkinter as ctk
import threading

# === UI Globals ===
_output_text = None
_prev_snapshot = {}
_stop_event = threading.Event()


def create_ui(parent_frame, colors):
    """Called from main.py to create the process monitor UI inside the purple area."""
    global _output_text, _prev_snapshot

    # Title
    title = ctk.CTkLabel(
        parent_frame,
        text="Process Monitor",
        font=ctk.CTkFont(size=20, weight="bold"),
        text_color=colors["text_gold"]
    )
    title.grid(row=0, column=0, padx=20, pady=(20, 10), sticky="w")

    # Frame for output
    output_frame = ctk.CTkFrame(parent_frame, fg_color=colors["highlight"], corner_radius=6)
    output_frame.grid(row=1, column=0, padx=20, pady=20, sticky="nsew")
    output_frame.grid_columnconfigure(0, weight=1)
    output_frame.grid_rowconfigure(0, weight=1)

    # Text output box
    textbox = ctk.CTkTextbox(
        output_frame,
        fg_color=colors["highlight"],
        text_color="white",
        font=ctk.CTkFont(family="Consolas", size=12),
        activate_scrollbars=True
    )
    textbox.grid(row=0, column=0, padx=10, pady=10, sticky="nsew")

    # Initial text
    textbox.insert("1.0", "Process Monitor is ready.\n\nMonitoring process creation and termination...\n")
    textbox.configure(state="disabled")

    _output_text = textbox

    # The UI is built but monitoring does not begin until start() is called
    # (i.e. when the user presses "Start Monitoring").
    return lambda: _cleanup()


def start():
    """Establish the process baseline and begin diffing. Monitoring turned on."""
    global _prev_snapshot
    _stop_event.clear()
    _prev_snapshot = get_current_processes()


def stop():
    """Stop diffing process snapshots."""
    _stop_event.set()


def _log_to_ui(message):
    """Write to the textbox in a thread-safe way"""
    global _output_text
    if _output_text and _output_text.winfo_exists():
        _output_text.after(0, _update_text_safely, _output_text, message)

def _update_text_safely(textbox, message):
    """Update the text widget from the main thread"""
    textbox.configure(state="normal")
    textbox.insert("end", message)
    textbox.see("end")
    textbox.configure(state="disabled")

def get_current_processes():
    """Return a dictionary of running processes {pid: info_dict}"""
    procs = {}
    for proc in psutil.process_iter(attrs=["pid", "name", "exe"]):
        try:
            procs[proc.info["pid"]] = proc.info
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue
    return procs

def _cleanup():
    """Clean up resources when the module is unloaded"""
    global _stop_event, _output_text
    _stop_event.set()  # Signal all threads to stop
    
    # Clear the reference to the textbox
    _output_text = None

def monitor():
    """
    Call this once per second using root.after() from main.py.
    It diffs the process table and shows new/terminated processes.
    """
    global _prev_snapshot

    # Only diff while running and visible.
    if _stop_event.is_set() or _output_text is None:
        return

    try:
        current_snapshot = get_current_processes()

        new_pids = set(current_snapshot) - set(_prev_snapshot)
        terminated_pids = set(_prev_snapshot) - set(current_snapshot)
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        for pid in new_pids:
            info = current_snapshot[pid]
            name = info.get("name", "Unknown")
            path = info.get("exe", "N/A")
            _log_to_ui(f"[{ts}] NEW     PID: {pid} | Name: {name} | Path: {path}\n")

        for pid in terminated_pids:
            info = _prev_snapshot[pid]
            name = info.get("name", "Unknown")
            _log_to_ui(f"[{ts}] EXITED  PID: {pid} | Name: {name}\n")

        _prev_snapshot = current_snapshot
    except Exception as e:
        _log_to_ui(f"[ERROR] Process monitor error: {str(e)}\n")