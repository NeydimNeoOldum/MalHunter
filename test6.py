import os, time

tmp = os.getenv("TEMP")
app = os.getenv("APPDATA")

# 1. Create a test file
with open(os.path.join(tmp, "malware_test.txt"), "w") as f:
    f.write("pwned")

# 2. Modify it
with open(os.path.join(tmp, "malware_test.txt"), "a") as f:
    f.write("\nmore data")

# 3. Rename it
os.rename(
    os.path.join(tmp, "malware_test.txt"),
    os.path.join(tmp, "malware_renamed.txt")
)

# 4. Delete it
os.remove(os.path.join(tmp, "malware_renamed.txt"))

#Same Process For APPDATA
with open(os.path.join(app, "malware_test.txt"), "w") as f:
    f.write("pwned")


with open(os.path.join(app, "malware_test.txt"), "a") as f:
    f.write("\nmore data")


os.rename(
    os.path.join(app, "malware_test.txt"),
    os.path.join(app, "malware_renamed.txt")
)


os.remove(os.path.join(app, "malware_renamed.txt"))
