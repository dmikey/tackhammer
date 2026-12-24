"""Exercise the native incremental reply state and worker preview filtering."""
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import telemetry


class LiveReply(unittest.TestCase):
    def test_worker_withholds_control_tokens(self):
        with patch.object(telemetry, "publish") as publish:
            for text in ("<thi", "<think>private", "<tool_call>", "ASK_USER", "tool_query", '{"action":'):
                telemetry.decode_monitor("local", None, lambda _: text)([1])
                self.assertIsNone(publish.call_args.kwargs["partial"])
            telemetry.decode_monitor("local", None, lambda _: "A draft\ufffd")([1])
            self.assertEqual(publish.call_args.kwargs["partial"], "A draft")

    def test_native_rewrite(self):
        source = Path(__file__).with_name("EditLab.swift").read_text()
        sample = source[source.index("struct InferenceSample:"):source.index("struct RequestTokens:")]
        stream = source[source.index("    var streamsReply ="):source.index("    @Published var metering")]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "main.swift"
            path.write_text("import SwiftUI\n" + sample + "final class Test {\n" + stream + "}\n" + CHECKS)
            subprocess.run(["swift", "-module-cache-path", tmp, str(path)], check=True)


CHECKS = r"""
let state=Test()
func frame(_ text:String?,_ stage:String="Decoding"){
 state.receiveSample(InferenceSample(stage:stage,partial:text))
}
frame("private")
precondition(state.sample?.partial==nil)
state.streamsReply=true
frame("Snow");frame("Snow fell")
precondition(state.sample?.partial=="Snow fell" && !state.revisingText)
frame(nil,"Checking")
precondition(state.sample?.partial=="Snow fell")
frame("","Retrying after repetition")
precondition(state.sample?.partial=="Snow fell" && state.revisingText)
frame("Rain");frame("Rain fell.")
precondition(state.sample?.partial=="Snow fell" && state.revisingText)
state.sample=InferenceSample(stage:"Starting")
frame("Next")
precondition(state.sample?.partial=="Next" && !state.revisingText)
print("PASS private, growing, checking, restart, divergent rewrite, reset")
"""
