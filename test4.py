# sample_schtasks.py
import subprocess
import time

TASK_NAME = "TestSampleTask"


def create_and_delete_task():
    # Create a task that pops calc.exe once, 1 minute from now
    run_time = time.strftime("%H:%M", time.localtime(time.time() + 60))

    created = False
    try:
        subprocess.run([
            "schtasks", "/Create",
            "/SC", "ONCE",
            "/TN", TASK_NAME,
            "/TR", "calc.exe",
            "/ST", run_time,
            "/F"
        ], check=True)
        created = True
        print(f"Scheduled task '{TASK_NAME}' created for {run_time}")

        # Keep the task alive longer than the Schedule Hunter's poll interval
        # (TASK_POLL_INTERVAL = 5s). If the task were created and deleted
        # within one poll gap the monitor could miss it, so wait long enough
        # for a couple of polls to catch both the add and the later removal.
        time.sleep(15)

    except subprocess.CalledProcessError as e:
        print(f"Error creating scheduled task: {e}")
    finally:
        # Always attempt cleanup so a test task is never left behind, even if
        # something failed partway through. Don't use check=True here so a
        # delete failure can't mask the original error.
        if created:
            result = subprocess.run(["schtasks", "/Delete", "/TN", TASK_NAME, "/F"])
            if result.returncode == 0:
                print(f"Scheduled task '{TASK_NAME}' deleted.")
            else:
                print(f"Warning: could not delete task '{TASK_NAME}' "
                      f"(exit code {result.returncode}). Remove it manually if it remains.")


if __name__ == "__main__":
    create_and_delete_task()
