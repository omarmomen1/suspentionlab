import subprocess, re, sys

PATCHES = [
    ("fix/apexsim-ky-standard-form", "/downloads/tyre-03-apexsim-ky-standard-form-8b8d6c5b.patch"),
    ("fix/tyre-display-truth", "/downloads/tyre-04-display-truth-9899bfaf.patch"),
    ("fix/tyre-default-peak-slip-angle", "/downloads/tyre-05-default-peak-slip-angle-e44937f7.patch"),
    ("fix/lapsim-magic-formula-wip", "/downloads/tyre-06-lapsim-magic-formula-ed4188f2.patch"),
]
BASE = "fix/14dof-tyre-utilisation"

def run(cmd, **kw):
    r = subprocess.run(cmd, shell=True, capture_output=True, text=True, **kw)
    if r.returncode != 0:
        print("FAILED:", cmd)
        print(r.stdout[-1500:], r.stderr[-1500:])
        sys.exit(1)
    return r.stdout.strip()

def message_of(patch):
    text = open(patch).read()
    m = re.search(r"^Subject: \[PATCH\] (.*?)\n\n(.*?)\n---", text, re.S | re.M)
    subject = m.group(1).strip()
    body = m.group(2).strip()
    return subject + "\n\n" + body + "\n"

run(f"git checkout -q {BASE}")
run(f"git reset --hard -q {BASE}")
for branch, patch in PATCHES:
    msg = message_of(patch)
    open("/tmp/msg.txt", "w").write(msg)
    run(f"git checkout -q -B {branch}")
    run(f"git apply --check {patch}")
    run(f"git apply {patch}")
    run("git add -A")
    run('git -c user.name="SuspensionLab Agent" -c user.email="agent@suspensionlab.local" commit -q -F /tmp/msg.txt')
    print(branch, "->", run("git rev-parse --short HEAD"), "|", run("git log -1 --pretty=%s"))
