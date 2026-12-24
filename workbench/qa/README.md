## Local writing and media regression checks

Run from the workbench directory on macOS. Use the build containing the native attachment test switch. Media fixtures contain only synthetic text.

```sh
fixtures=$(mktemp -d)
swift_source="$PWD/qa/MediaFixtures.swift"
(cd "$fixtures" && swift "$swift_source")
python3 qa/native_replies.py "$HOME/Applications/Tackhammer.app" --cases qa/writing_media.json --fixtures "$fixtures" --heavy --caps 1536 3200
```

This driver submits messages through the native offline verification path. Its file-based memory limit may reduce available memory. The driver lifts that limit after seeing a wait. OS admission checks remain active. Treat a blocked or missing reply as a failure. The chat audit flags artifact proposals for separate inspection. Do not infer that a file was written from a proposal.

Review the two repeated story openings independently for plot, pacing and imagery. Check the retelling against the original events and the setting change against the requested new location. Count nonempty verse lines. Read poster text against the PNG and verify page references against the PDF. Verify the résumé text and numbers from the artifact itself. A valid chat receipt never proves the underlying result.
