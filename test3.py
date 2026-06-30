import winreg as reg
import time

# The Registry Hunter watches common persistence / autorun locations (not the
# whole registry -- that caused the UI to freeze). So this test writes to
#   HKCU\Software\Microsoft\Windows\CurrentVersion\Run
# the classic "run at logon" key abused by malware for persistence. Adding,
# modifying and removing a value there is exactly what the hunter looks for.

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "TestDummyAutorun"

# The hunter re-snapshots every POLL_INTERVAL (2s); wait a bit longer than that
# between steps so each change is caught as a separate event.
STEP_DELAY = 3


def main():
    print("Registry Hunter Test (persistence / autorun)")
    print("============================================")
    print("Open the Registry Hunter panel and press 'Start Monitoring' first.")
    print("Press Enter to start the test, or Ctrl+C to quit.")
    input()

    try:
        key = reg.OpenKey(reg.HKEY_CURRENT_USER, RUN_KEY, 0, reg.KEY_SET_VALUE)
    except OSError as e:
        print(f"Could not open Run key: {e}")
        return

    try:
        # 1. Add a fake autorun entry (simulates malware persistence)
        reg.SetValueEx(key, VALUE_NAME, 0, reg.REG_SZ, r"C:\Windows\System32\calc.exe")
        print(f"Added autorun value '{VALUE_NAME}' -> calc.exe")
        time.sleep(STEP_DELAY)

        # 2. Modify the entry
        reg.SetValueEx(key, VALUE_NAME, 0, reg.REG_SZ, r"C:\Windows\System32\notepad.exe")
        print(f"Modified autorun value '{VALUE_NAME}' -> notepad.exe")
        time.sleep(STEP_DELAY)

    finally:
        # 3. Always remove the entry so no autorun persistence is left behind,
        #    even if something failed partway through.
        try:
            reg.DeleteValue(key, VALUE_NAME)
            print(f"Removed autorun value '{VALUE_NAME}'")
        except OSError as e:
            print(f"Warning: could not remove '{VALUE_NAME}': {e}. Remove it manually.")
        reg.CloseKey(key)
        time.sleep(STEP_DELAY)

    print("\nDone. The Registry Hunter should have logged ADDED, MODIFIED and REMOVED.")


if __name__ == "__main__":
    main()
