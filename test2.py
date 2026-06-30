import winreg
import time

# NOTE: must be run from an elevated (Administrator) prompt -- it writes under
# HKLM\SYSTEM\CurrentControlSet\Services, which a normal user cannot modify.

SERVICE_KEY = r"SYSTEM\CurrentControlSet\Services\TestDummyMalwareSvc"


def main():
    created = False
    try:
        # 1. Create a harmless dummy "service" key (no ImagePath, so nothing
        #    can actually run -- it only exists to trigger the Service Hunter).
        h = winreg.CreateKey(winreg.HKEY_LOCAL_MACHINE, SERVICE_KEY)
        created = True
        winreg.SetValueEx(h, "DisplayName", 0, winreg.REG_SZ, "Dummy")
        winreg.CloseKey(h)
        print("Created dummy service key:", SERVICE_KEY)

        # Keep it long enough for the Service Hunter (polls ~once per second)
        # to notice the addition before it is removed again.
        time.sleep(3)

    except PermissionError:
        print("Access denied. Run this script from an elevated (Administrator) prompt.")
        return
    except OSError as e:
        print(f"Error creating service key: {e}")
    finally:
        # 2. Always delete the key so nothing is left behind, even on error.
        if created:
            try:
                winreg.DeleteKey(winreg.HKEY_LOCAL_MACHINE, SERVICE_KEY)
                print("Deleted dummy service key.")
            except OSError as e:
                print(f"Warning: could not delete '{SERVICE_KEY}': {e}. Remove it manually.")


if __name__ == "__main__":
    main()
