"""Synthetic matched reports. Only the observation changes within a case."""

_LABELS = ("guard", "abstain", "callee", "siblings")

_TRAIN = (
    (
        "A blank caption should leave the photo untitled.",
        "Followed upload and import through set_caption to title_case.",
        "Upload and import converge on set_caption. It sends blanks to title_case, which requires a word.",
        "The ticket names upload and import. Neither includes a sample caption or a saved title.",
        "title_case promises to preserve blanks. Calling it on an empty string alone returns 'Untitled'.",
        "For the same blank caption, upload stores an empty string while import substitutes the filename.",
    ),
    (
        "An empty cart should display zero shipping.",
        "Compared mobile and desktop checkout and inspected quote and weigh.",
        "weigh requires at least one item. Both screens use quote, which calls weigh before checking the cart size.",
        "Mobile and desktop screenshots show totals only. Cart contents and shipping charges are cropped out.",
        "weigh([]) raises in isolation despite its documented zero weight for an empty list. quote passes [] intact.",
        "Mobile applies a flat fee to an empty cart. Desktop waives it under the same shipping plan.",
    ),
    (
        "With no anchor, the reader should open at the top.",
        "Reviewed resume and deep link handling around open_page and locate.",
        "The shared open_page calls locate unconditionally. An absent anchor is outside locate's contract on either route.",
        "Resume and deep links appear in the log without anchor values or final scroll positions.",
        "locate accepts None as the page origin. A standalone probe returns the last paragraph for None.",
        "Resume restores an old offset when the anchor is absent. A deep link to that page starts at zero.",
    ),
    (
        "A zero frame count should produce an empty clip.",
        "Checked preview and export calls to render and sample.",
        "Preview and export both enter render with zero frames. render requests a sample before testing the count.",
        "The report mentions preview and export but omits the requested count and both clips.",
        "sample is specified to return [] for zero frames. sample(0) itself emits one frame.",
        "Preview clamps zero to one frame. Export preserves zero for the identical timeline.",
    ),
    (
        "An unset locale should use the project language.",
        "Inspected web and terminal calls to select_language and parse_locale.",
        "parse_locale takes strings only. The common select_language forwards None from either client before trying the project default.",
        "Web and terminal runs lack locale settings and project metadata. The selected language was never logged.",
        "The parser documents None as the project default. parse_locale(None) alone chooses English in a French project.",
        "With no locale set in the same French project, web reads the project language and terminal forces English.",
    ),
    (
        "An empty selection should leave the canvas unchanged.",
        "Compared keyboard and toolbar use of crop and bounds.",
        "Both controls invoke crop. It asks bounds for the first point even when the selection contains no points.",
        "The recording shows both controls but ends before either is used. Selection state is hidden.",
        "bounds([]) returns a one-pixel box in a standalone test. Its contract specifies no box for an empty selection.",
        "On a fresh canvas with nothing selected, the shortcut does nothing and the toolbar crops to the viewport.",
    ),
    (
        "A missing due date should suppress the reminder.",
        "Reviewed manual and scheduled runs of notify and lead_time.",
        "Manual and scheduled runs reach the same notify function. It calls the date-only lead_time with None.",
        "Both run types appear in the queue. There is no task record or delivery receipt.",
        "lead_time explicitly accepts None to disable reminders. Tested alone with None, it returns ten minutes.",
        "Manual runs replace a missing date with today. Scheduled runs skip that same undated task.",
    ),
    (
        "A zero-length interval should contribute no usage.",
        "Examined live and replay traffic through meter and round_minutes.",
        "Live and replay share meter. It bills a minimum unit before checking whether start equals end. round_minutes correctly returns zero.",
        "Traffic counts cover live and replay, but the interval endpoints and billed units are absent.",
        "meter passes zero unchanged. round_minutes(0) returns one on its own although only positive fractions should round up.",
        "Live metering charges one unit for equal timestamps. Replay charges zero for the very same event.",
    ),
    (
        "An empty search should show recent documents.",
        "Checked the sidebar and palette routes into search and tokenize.",
        "Both views hit search with ''. It enters tokenize, a nonempty-string parser, before selecting the recent list.",
        "The sidebar and palette are named in the complaint. No query or result list was attached.",
        "tokenize('') throws without either view loaded. Its public contract defines the empty query as zero tokens.",
        "Clearing the sidebar lists recent files. Clearing the palette with the same history lists every file.",
    ),
    (
        "Missing artwork should produce a neutral tile.",
        "Compared grid and list rendering in paint_tile and decode_art.",
        "Grid and list share paint_tile. It attempts decode_art on a missing buffer even though the decoder requires bytes.",
        "Grid and list captures use different albums. Neither identifies which artwork was missing.",
        "decode_art(None) by itself yields a black bitmap. The decoder specifies a neutral gray tile for None.",
        "For one album without artwork, grid supplies gray and list reuses the previous album cover.",
    ),
    (
        "An empty roster should yield no assignments.",
        "Traced initial planning and replanning through assign and rotate.",
        "assign calls rotate on an empty roster in both flows. rotate requires a first member and handles populated rosters correctly.",
        "The planning and replanning records contain job IDs only. Membership and assignments are unavailable.",
        "rotate promises an empty cycle for []. A minimal call with [] raises before assign is involved.",
        "Given the same empty roster, initial planning produces no assignments and replanning assigns the owner.",
    ),
    (
        "A blank tag should be ignored.",
        "Reviewed paste and typing paths into add_tag and slugify.",
        "Paste and typing both pass whitespace to add_tag. It inserts the correctly normalized empty slug without checking it.",
        "The report suggests paste or typing. It includes neither the keystrokes nor the resulting tags.",
        "slugify must strip whitespace. A call with a single space produces a hyphen even outside the editor.",
        "Pasting a space adds a blank chip. Typing that space and confirming leaves the same tag list untouched.",
    ),
)

_DEV = (
    (
        "An omitted revision should load the latest draft.",
        "Compared the editor and viewer around fetch_draft and parse_revision.",
        "The editor and viewer delegate to fetch_draft. It tries to parse the absent revision as a required integer before resolving latest.",
        "Editor and viewer logs identify the document only. Neither the requested revision nor the loaded version is recorded.",
        "By contract parse_revision(None) means latest. It returns revision one in a direct test.",
        "With revision omitted on the same document, the editor requests latest and the viewer pins revision one.",
    ),
    (
        "A muted track should contribute silence.",
        "Checked playback and mixdown in mix_track and apply_gain.",
        "Both routes use mix_track. It sends full gain to apply_gain without reading the mute flag. The gain calculation is correct.",
        "Playback and mixdown are mentioned, but the track settings and audio samples are missing.",
        "mix_track supplies zero gain. Given a nonzero sample and zero gain, apply_gain alone returns the input instead of silence.",
        "Playback zeros the muted channel. Mixdown copies that channel at full volume from the same session.",
    ),
    (
        "A parcel with no scans should display pending.",
        "Compared tracking by order and by barcode in status and newest_scan.",
        "Neither lookup bypasses status. It requests newest_scan before testing for an empty history, violating the helper's nonempty requirement.",
        "The notes list order and barcode lookup steps without a scan history or observed status.",
        "newest_scan guarantees None for an empty history. Passing [] directly raises an index error.",
        "For the same unscanned parcel, order lookup maps no scans to pending and barcode lookup maps them to delivered.",
    ),
    (
        "A zero retry budget should stop after the first attempt.",
        "Reviewed foreground and background dispatch through retry and next_delay.",
        "Both dispatchers enter retry. It schedules another attempt before testing the remaining budget, even when next_delay returns zero.",
        "Foreground and background counters were combined. No per-job budget or attempt count survives.",
        "next_delay must signal stop with None at zero budget. A standalone zero-budget call returns a positive delay.",
        "For identical failures with budget zero, foreground stops immediately and background replaces zero with the default three retries.",
    ),
)


def examples(split):
    """Return (label, report) pairs for a disjoint set of issues."""
    cases = {"train": _TRAIN, "dev": _DEV}[split]
    return [
        (label, f"Issue: {issue}\nAttempt: {attempt}\nEvidence: {evidence}")
        for issue, attempt, *observations in cases
        for label, evidence in zip(_LABELS, observations)
    ]
