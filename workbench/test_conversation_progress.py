"""Exercise the native chat status policy without loading the model."""
from pathlib import Path
import shutil
import subprocess
import unittest


@unittest.skipUnless(shutil.which("swift"), "Swift toolchain required")
class ConversationProgressTests(unittest.TestCase):
    def test_public_progress(self):
        source = Path(__file__).with_name("EditLab.swift").read_text()
        start = source.index("enum ConversationProgress {")
        end = source.index("\n}", start) + 2
        checks = """
        let update = ConversationProgress.update
        precondition(update([]) == nil)
        for event in ["Plan · 3", "Decoding", "Tool · private-argument", "Planning",
                      "Waiting for another local task to release the model"] {
            precondition(update([event]) == nil)
        }
        for event in ["Context automatically compacted", "Retrying after repetition",
                      "Checking the revised scene against earlier events",
                      "Developing the scene before the ending",
                      "Finishing the story from the last complete scene",
                      "Waiting for memory · private-argument",
                      "Memory available · resuming private-argument"] {
            let message = update(["Planning", event])!
            precondition(!message.contains("private-argument") && message.count < 110)
            precondition(update([event, "Decoding"]) == nil)
        }
        """
        subprocess.run(["swift", "-"], input=source[start:end] + "\n" + checks,
                       text=True, check=True, timeout=90)
