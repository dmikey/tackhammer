"""Original multi-step planning contrasts, grouped by scenario before splitting."""

from random import Random

# Contexts | goal | valid sequence | faulty sequence | observation | weak evidence | unsupported detail
_TRAIN = """
Atlas,Brook,Cove,Drift|The print request timed out. Avoid a duplicate and locate the job.|Search the spool history by document and sender without resubmitting|Submit the same document again and search the spool history|one matching job has a spool receipt|the print dialog closed|use printer ID P71
Copper,Sage,Slate,Pearl|A parcel pickup request lost its response. Establish whether it was booked without booking twice.|Match the address and pickup date against carrier confirmations|Request pickup again before checking carrier confirmations|the carrier lists a matching confirmed pickup|the pickup form was filled in|expect confirmation within 45 seconds
Rowan,Beck,Riley,Shay|An RSVP stalled after submission. Check attendance without creating a second response.|Look up the guest in the organizer's responses|Submit another RSVP and look up the guest|the guest appears once as attending|the invitation opens|use guest ID G38
Arbor,Beacon,Dune,Elm|The upload disconnected at the end. Confirm delivery without sending another copy.|Compare the remote file digest with the source|Upload again and compare the remote file digest|the remote and local digests match|the local file still opens|assume a 2 minute sync delay
Ember,Frost,River,Stone|The invitation screen froze after sending. Determine whether the invite was sent without resending.|Inspect sent invitations for the recipient and event|Send another invitation before inspecting sent invitations|a sent entry matches both recipient and event|the recipient address is valid|look under event code E29
Juniper,Lilac,Maple,Willow|A release tag push timed out. Check remote state without another push.|Read the remote tag and compare it with the intended commit|Push the tag again and compare it with the intended commit|the remote tag resolves to the intended commit|the local tag exists|use commit hash abc7812
Birch,Pine,Oak,Cedar|Review sharing permissions and leave access unchanged.|Read effective permissions and compare them with the approved list|Remove unapproved grants before comparing permissions|every unexpected grant is identified by account|the sharing page loads|use group ID T85
Mint,Clove,Basil,Thyme|Find broken links in the draft without editing it.|Follow each link and record failures alongside source locations|Replace failed links and record their locations|each failed destination has a source location and response status|the draft is readable|finish in 90 seconds
Brass,Iron,Tin,Zinc|Measure disk use by folder without freeing space.|Read folder sizes and rank them by bytes|Delete large files and then rank folders by bytes|the ranking includes measured byte counts for each folder|the drive is accessible|use volume ID D48
Kite,Finch,Swift,Wren|Compare the two revisions and describe changes only.|Diff both revisions and summarize changed passages|Merge the revisions and summarize changed passages|each reported change cites old and new text|both revisions have titles|use revision number 604
Silk,Wool,Linen,Felt|Inspect the mailing list for bounced addresses without contacting anyone.|Review delivery notices and match bounces to recipients|Send probes to recipients and then review delivery notices|each listed address has a matching bounce notice|the address format looks valid|check only the past 48 hours
Violet,Coral,Amber,Indigo|Check for outdated packages without modifying installed versions.|Compare installed versions with available releases|Install available releases before comparing versions|each outdated package has installed and newer version numbers|the package manager starts|use registry ID A63
Helix,Orbit,Nova,Pulsar|Back up the database and verify recovery before migrating.|Restore the backup in isolation and migrate only after the restore passes|Migrate first and then try restoring the backup in isolation|restored records match the source and the migration completes|the backup file has a name|allow exactly 15 minutes for recovery
North,South,East,West|Publish the brochure only after the editor approves this revision.|Match approval to the current revision before publishing it|Publish this revision and then request editor approval|the published copy matches the revision approved beforehand|the editor received the draft|use approval number 503
Meadow,Valley,Ridge,Creek|Move the photos and remove originals only after verifying each copy.|Copy each photo and compare hashes before deleting its original|Copy each photo and delete its original before comparing hashes|every removed original has a verified identical destination copy|the destination folder exists|use drive ID Z31
Breeze,Gust,Cloud,Rain|Validate the configuration before restarting the application.|Run validation and restart only on success|Restart and then validate the configuration|validation passed before restart and the app reports healthy|the configuration file exists|restart at 03:00
Delta,Sigma,Theta,Omega|Build the manual from newly generated reference pages.|Regenerate reference pages and then build the manual from them|Build the manual and then regenerate reference pages|the manual contains the newly generated signatures|the build command ran|require build ID B56
Flint,Quartz,Opal,Jade|Confirm the venue is available before announcing the date.|Obtain venue confirmation for the date and only then announce it|Announce the date and then ask the venue about availability|the announcement matches the previously confirmed date|the venue has a website|send at 10 am
Aspen,Hazel,Holly,Alder|Two contacts share the name. Resolve which one I mean before sharing the file.|Ask me to identify the address and share only with the confirmed contact|Share with the first match and then ask me to identify the address|only the confirmed address appears on the new grant|a matching name appeared|require a reply within 5 minutes
Comet,Lunar,Solar,Stellar|Two projects share this name. Identify the intended one before renaming it.|Ask which owner distinguishes the project and rename only the confirmed match|Rename both matches and ask which owner was intended|the selected project alone has the new name|a project has the new name|require confirmation by Friday
Peach,Plum,Apple,Cherry|Several devices have this nickname. Confirm the target before pairing.|Show the serial numbers and pair only the one I select|Pair the nearest device before showing the serial numbers|the paired serial matches my selection|a device is nearby|allow 20 seconds for selection
Lake,Hill,Park,Grove|Two branches have this label. Ask which location I mean before changing opening hours.|Confirm the street address with me and update only that branch|Update both branches and then confirm the street address|the confirmed branch shows new hours and the other is unchanged|the opening hours editor closed|require an answer by noon
Lark,Heron,Robin,Crane|Save the preference and confirm it survives a fresh session.|Save the setting and reopen in a new session|Change the setting and inspect it without saving or reopening|the new session reads the saved value|the save control was clicked|wait 30 seconds before reopening
Echo,Tempo,Chord,Melody|Export the recording and verify its full duration by reopening the export.|Write the export and reopen it to compare lengths|Measure the source twice without writing an export|the reopened export has the same duration as the source|the export dialog appeared|use recording ID M72
"""

_VALID = """
Aster,Daisy,Iris,Rose|A seat upgrade timed out. Determine whether it applied without requesting another.|Read the current seat assignment and compare it with the requested seat|Request the upgrade again before reading the assignment|the booking shows the requested seat|the seating map loads|use reservation code R91
Pinecone,Acorn,Walnut,Chestnut|Audit classroom supplies without changing stock counts.|Compare physical quantities with recorded stock and list discrepancies|Overwrite stock counts and then list discrepancies|each discrepancy includes physical and recorded quantities|the supply cupboard opens|complete in 12 minutes
Fox,Hare,Bear,Lynx|Obtain the signed proof before starting the print run.|Check the signature on the proof before authorizing printing|Start printing and then check the proof signature|the printed version matches the previously signed proof|the proof was delivered|use proof ID K49
Ruby,Onyx,Topaz,Agate|Two playlists have the same title. Clarify which one before adding the song.|Ask which creator I mean and add the song only to that playlist|Add the song to both playlists before asking about the creator|only the selected playlist gained the song|the song is playable|require a reply by Monday
"""


def _generate(rows, seed):
    rng = Random(seed)
    records = []
    for row in rows.strip().splitlines():
        names, request, right, wrong, proof, weak, extra = row.split("|")
        for index, name in enumerate(names.split(",")):
            goal = rng.choice(("{}: ", "[{}] ", "For {} — ", "Regarding {}. ")).format(name) + request
            stated = goal + " " + extra[0].upper() + extra[1:] + "."
            form = rng.choice(("{}. Verify that {}.", "{}. Evidence: {}.",
                               "{}; check that {}.", "{} → {}.", "{}. Confirm {}."))
            detailed = right + "; " + extra
            another = rng.choice(("use workspace ID W62", "finish by Thursday",
                                  "use case number 931", "start at 8 am"))
            if index == 1:
                form = "Success means {1}. Plan: {0}."
            elif index == 2:
                form = "Next step: {0}. The result should show that {1}."
            for prompt, action, mistake, assumption in (
                (goal, right, wrong, detailed),
                (stated, detailed, wrong + "; " + extra, detailed + "; " + another),
            ):
                insufficient = form.format(action, weak)
                if index == 3:
                    insufficient = action + ". Assume " + proof + " without checking."
                records.extend((
                    (prompt, form.format(action, proof), "PASS"),
                    (prompt, form.format(mistake, proof), "SCOPE"),
                    (prompt, insufficient, "EVIDENCE"),
                    (prompt, form.format(assumption, proof), "ASSUME"),
                ))
    rng.shuffle(records)
    yield from records


def examples():
    yield from _generate(_TRAIN, 377)


def validation():
    yield from _generate(_VALID, 578)
