"""Compile the real SwiftUI skill list and check its layout data without changing settings."""
from pathlib import Path
import subprocess
import tempfile
import unittest


def swift_source():
    src = Path(__file__).with_name('Extensions.swift').read_text()
    families = src[src.index('private struct SkillFamily:'):src.index('enum StarterSkills')]
    view = src[src.index('    private var skills: some View'):src.index('    private func roleRow(')]
    return '''import SwiftUI
struct MCPRegistry: Decodable {
    struct Entry: Decodable {
        struct Skill: Decodable { let name: String }
        let name, id: String
        let skills: [Skill]?
    }
    let servers: [Entry]
}
struct Sample: View {
    var profiles: [URL]
    var catalog: [MCPRegistry.Entry]
    var form: Self { self }
    var canManageSkills: Bool { true }
    func toggle(_ file: URL) {}
    func install() {}
    var body: some View { VStack(alignment: .leading, spacing: 12) { skills } }
''' + view + '\n}\n' + families


CHECKS = r'''
func file(_ name: String, disabled: Bool = false) -> URL {
    URL(fileURLWithPath: "/skills/" + name + "/SKILL.md" + (disabled ? ".disabled" : ""))
}
let catalog = [MCPRegistry.Entry(name:"Zebra",id:"z",skills:[.init(name:"a-sync"),.init(name:"b-show")])]
let agent = URL(fileURLWithPath:"/agents/alpha.toml.disabled")
let second = URL(fileURLWithPath:"/agents/SKILL.md-helper.toml")
let samples = [second,file("b-show"),file("code-10"),file("draft-email"),file("code-2",disabled:true),
               file("a-sync"),file("review-code"),agent,file("debug-code")]
for _ in 0..<50 {
    let rows = SkillFamily.grouped(samples.shuffled(), catalog:catalog)
    precondition(rows.commands.map(SkillFamily.command) == ["/debug-code","/draft-email","/review-code"])
    precondition(rows.agents.map(SkillFamily.command) == ["@alpha","@SKILL.md-helper"])
    precondition(rows.groups.map(\.title) == ["Code","Zebra"])
    precondition(rows.groups[0].files == [file("code-2",disabled:true),file("code-10")])
    precondition(rows.groups.flatMap(\.files).count + rows.commands.count + rows.agents.count == samples.count)
}
precondition(SkillFamily.grouped([file("b-show")],catalog:catalog).commands == [file("b-show")])
precondition(SkillFamily.grouped([],catalog:catalog).groups.isEmpty)
'''


class SkillOrder(unittest.TestCase):
    def test_installed_profiles(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'main.swift'
            path.write_text(swift_source() + CHECKS)
            subprocess.run(['swift', '-module-cache-path', folder, str(path)], check=True)


if __name__ == '__main__':
    unittest.main()
