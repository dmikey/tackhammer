"""Offline regression check for a real macOS Tackhammer window, using temporary history."""
import json
import os
from pathlib import Path
import random
import re
import subprocess
import sys


def check(app):
    project, stop = random.sample(("Juniper", "Cedar", "Birch", "Maple", "Willow"), 2)
    messages = [
        "/skills",
        f"Our new project is called {project}. Reply with its name only.",
        f"My train stop is {stop}. Reply with the stop name only.",
        "What did we name the project? Give just the name.",
        "Which stop did I mention? Give just the name.",
    ]
    env = dict(os.environ, TACKHAMMER_TEST_PROJECT_GOAL=json.dumps(messages),
               TACKHAMMER_VERIFY_LANES="mmsms")
    for key in ("TACKHAMMER_VERIFY_PARALLEL", "TACKHAMMER_VERIFY_ATTACHMENT", "TACKHAMMER_VERIFY_MODE"):
        env.pop(key, None)
    cmd = [app / "Contents/MacOS/Tackhammer", "--verify-project-chat", "--verify-skills",
           "--verify-turns", "--verify-alignment", "-ApplePersistenceIgnoreState", "YES",
           "-memoryEnabled", "NO", "-idleSuggestions", "NO", "-projectRecall", "NO",
           "-workOffline", "YES", "-approvals", "Auto", "-preferredEngine", "Automatic",
           "-workspace", ""]
    try:
        for attempt in range(2):
            result = subprocess.run(cmd, env=env, stdout=subprocess.PIPE, text=True, timeout=300)
            # Only a confirmed failure before mounting is safe to retry.
            if (attempt or result.returncode != 7 or "No workspace window appeared" not in result.stdout
                    or "Workspace mounted" in result.stdout or "Conversation ready" in result.stdout):
                break
            print("No window opened. Retrying startup once before any messages were submitted.")
    except subprocess.TimeoutExpired as exc:
        print((exc.stdout or b"").decode(errors="replace")[-600:])
        raise SystemExit("Timed out waiting for the conversation") from exc
    lines = result.stdout.splitlines()
    # Avoid printing the local skill catalog or unrelated app settings.
    for line in lines:
        if line.startswith(("Waiting for workspace", "Workspace", "Conversation ready",
                            "lane ", "Turn ", "Aligned ", "Composer alignment", "turn ", "No workspace")):
            print(line)
    result.check_returncode()
    lanes = [line.split()[1] for line in lines if line.startswith("lane ")]
    if lanes != ["main", "main", "side", "main", "side"]:
        raise SystemExit("Missing or unexpected chat turns")
    if sum(line.startswith("Aligned composer bottoms ") for line in lines) != 2:
        raise SystemExit("Missing window measurements")
    for index, expected in enumerate((project, stop, project, stop), 2):
        answer = next((s for s in lines if s.startswith(f"turn {index} ")), "")
        other = project if expected == stop else stop
        if not re.search(rf"\b{expected}\b", answer, re.I) or re.search(rf"\b{other}\b", answer, re.I):
            raise SystemExit(f"Turn {index} did not preserve the right context")
    print("PASS main chat, side chat, follow-ups and alignment")


if __name__ == "__main__":
    check(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path.home() / "Applications/Tackhammer.app")
