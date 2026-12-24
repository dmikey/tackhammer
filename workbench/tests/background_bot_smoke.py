"""Exercise the installed app in a disposable macOS login-agent domain.

Run with python3 tests/background_bot_smoke.py. Requires local model assets, a GUI
login session and APFS clone support. Does not register a real login item.
"""
import json
import os
from pathlib import Path
import plistlib
import subprocess
import tempfile
import time
import uuid


def run(*args):
    subprocess.run(args, check=True)


def identifier():
    return str(uuid.uuid4()).upper()


def clock():
    return time.time() - 978307200  # Foundation reference date


def exercise(home):
    app = home / "Tackhammer.app"
    run("cp", "-cR", Path.home() / "Applications/Tackhammer.app", app)
    bundle = "local.tackhammer.agent." + identifier()
    run("/usr/libexec/PlistBuddy", "-c", "Set :CFBundleIdentifier " + bundle,
        app / "Contents/Info.plist")
    run("codesign", "--force", "--sign", "-", app)
    exe = str(app / "Contents/MacOS/Tackhammer")
    domain = "gui/" + str(os.getuid())
    label = bundle + ".bots"
    env = {"CFFIXED_USER_HOME": str(home)}
    path = home / "Library/Application Support/ImpulseAI Coding Studio/sessions.bots.json"
    path.parent.mkdir(parents=True)
    agent = home / "Library/LaunchAgents" / (label + ".plist")
    agent.parent.mkdir(parents=True)
    agent.write_bytes(plistlib.dumps(dict(
        Label=label, ProgramArguments=[exe, "--background-bots"], EnvironmentVariables=env,
        RunAtLoad=True, StartInterval=30, ProcessType="Background", LimitLoadToSessionType="Aqua")))
    task = "Remind me to stretch every hour."
    deadline = clock() + 12
    bot = dict(id=identifier(), plan=dict(name="Stretch", task=task, minutes=60, tools=[], skills=[]),
               root="", internet=False, grants={}, paused=False, messages=[],
               timer=dict(id=identifier(), message=task, minutes=60, next=deadline, paused=False))

    def read():
        return json.loads(path.read_text())[0]

    def save():
        path.write_text(json.dumps([bot]))

    def wait(predicate, seconds=180):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            item = read()
            if predicate(item):
                return item
            time.sleep(.25)
        raise TimeoutError(read())

    def launch(*args):
        return subprocess.Popen([exe, *args], env=dict(os.environ, **env))

    def boot():
        run("launchctl", "bootstrap", domain, agent)

    def unload():
        run("launchctl", "bootout", domain + "/" + label)
        time.sleep(2)

    processes = []
    try:
        run("defaults", "write", bundle, "preferredEngine", "0.6B local")
        save()
        gui = launch()
        processes.append(gui)
        time.sleep(5)
        assert gui.poll() is None and clock() < deadline
        gui.terminate()
        gui.wait(15)
        assert not read()["messages"]
        boot()
        pending = wait(lambda b: b.get("pendingRun") or b["messages"])
        for _ in range(3):
            processes.append(launch("--background-bots"))
        for p in processes[1:]:
            assert p.wait(120) == 0
        bot = wait(lambda b: b["messages"])
        message = bot["messages"][0]
        assert len(bot["messages"]) == 1 and not bot.get("pendingRun")
        assert message["automatic"] and "stretch" in message["answer"].lower()
        if pending.get("pendingRun"):
            assert message["id"] == pending["pendingRun"]
        assert bot["timer"]["next"] == deadline + 3600
        print("PASS closed GUI and three competing workers produced one reminder", flush=True)
        unload()
        boot()
        time.sleep(5)
        gui = launch()
        processes.append(gui)
        time.sleep(5)
        assert gui.poll() is None and read() == bot
        gui.terminate()
        gui.wait(15)
        unload()
        print("PASS agent and GUI relaunch without duplicate", flush=True)
        bot["timer"]["next"] = clock() - 7300
        bot["pendingRun"] = token = identifier()
        save()
        boot()
        bot = wait(lambda b: len(b["messages"]) == 2)
        assert not bot.get("pendingRun") and bot["messages"][-1]["id"] == token
        assert bot["timer"]["next"] > clock()
        print("PASS interrupted read retained ID and missed intervals coalesced", flush=True)
        unload()
        project = home / "project"
        project.mkdir()
        protected = project / "greeting.txt"
        protected.write_text("Helo")
        before = protected.stat().st_mtime_ns
        task = "Use Bash to inspect greeting.txt and correct its spelling."
        bot.update(id=identifier(), root=str(project), projectInputs={"edit": protected.name},
                   directoryID=f"{project.stat().st_dev}-{project.stat().st_ino}", messages=[],
                   plan=dict(name="Proofreader", task=task, minutes=5, tools=["bash", "edit"], skills=[]),
                   timer=dict(id=identifier(), message=task, minutes=5, next=clock()-20, paused=False))
        save()
        boot()
        bot = wait(lambda b: b["paused"])
        assert not bot.get("pendingRun") and not bot["messages"]
        assert protected.stat().st_mtime_ns == before
        print("PASS missing approval blocked edit", flush=True)
    finally:
        for p in processes:
            if p.poll() is None:
                p.terminate()
                p.wait(15)
        subprocess.run(["launchctl", "bootout", domain + "/" + label], stderr=subprocess.DEVNULL)
        subprocess.run(["defaults", "delete", bundle])


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir="/private/tmp") as folder:
        exercise(Path(folder))
