"""Run the actual SwiftUI footer with live-event sequences, without loading weights."""
from pathlib import Path
import subprocess
import tempfile

source = Path(__file__).resolve().parents[1].joinpath('EditLab.swift').read_text()
views = source[source.index('private struct RevisionStatus:'):source.index('private final class CanvasTrailState:')]
checks = """
let app = NSApplication.shared
let cases: [([String],Bool,String?)] = [
    (["Decoding"],false,nil),
    (["Checking an alternate ending","Decoding"],false,"Revising the ending…"),
    (["Finishing the story from the last complete scene","Decoding"],true,"Revising the ending…"),
    (["Checking the resolution against the original request"],true,"Checking the ending…"),
    (["Revising the draft against your instructions","Decoding"],false,"Revising the draft…"),
    (["Decoding"],true,"Revising…"),
    (["Starting"],false,nil)
]
for (events,edited,expected) in cases {
    precondition(ConversationProgress.revision(events,edited:edited) == expected)
    for width in [290,810] {
        let view = NSHostingView(rootView: RevisionStatus(edited:edited,events:events,trace:{ _ in }).frame(width:CGFloat(width)))
        let height = view.fittingSize.height
        precondition(expected == nil ? height == 0 : height > 10 && height < 46)
    }
}
print("Passed 14 revision footer checks")
"""
with tempfile.TemporaryDirectory() as directory:
    file = Path(directory)/'check.swift'
    file.write_text('import SwiftUI\n' + views + checks)
    subprocess.run(['swift',str(file)],check=True)
