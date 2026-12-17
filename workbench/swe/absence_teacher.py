"""Original diagnostic cases about optional inputs and result contracts."""

_LABELS = ("guard", "protocol", "callee", "siblings", "abstain")


def _case(issue, attempt, *observations):
    assert len(observations) == len(_LABELS)
    return [(issue, attempt, observation) for observation in observations]


_TRAIN = (
    _case("Clearing the byline restores the author.", "Followed an explicit empty string.",
          "Only omission means inherit. The editor tests truthiness and skips the update before dispatch.",
          "The payload is correct. AnonymousPost inherits Post.author_text, which always prints the owner. This subtype must supply its own blank author_text.",
          "The update reaches storage. Calling resolve_name('', owner) alone selects owner because it uses or for a None-only fallback.",
          "Both editors support clearing. Inline sends an empty string, full edit drops the key during submission.",
          "The log shows a blank for both missing keys and empty strings. No request body survived."),
    _case("A cleared playlist fills with recommendations.", "Replayed with zero tracks.",
          "Suggestions require an absent list. The controller starts the recommender whenever length is zero.",
          "The player calls seed_tracks on ManualQueue. It inherits the automatic queue's suggestions despite the manual queue contract requiring an empty seed.",
          "The controller passes []. Directly invoking prepare_queue([]) appends suggestions in its default initialization.",
          "Desktop and mobile must both save empty lists. Desktop writes [], mobile deletes the preference and triggers defaults.",
          "The replay starts after synchronization. Neither the saved tracks nor the initial queue state was captured."),
    _case("Removing a larger set of weekdays adds days.", "Compared Monday minus all weekdays with the reverse.",
          "The fast path swaps inputs when the left is smaller. Its eligibility check should allow only commutative operations.",
          "The native set defers to Days.__rsub__. That method computes self minus other even though self was on the right.",
          "The parser supplies the correct order. Direct calls to subtract_days sort the arguments by size before taking the difference.",
          "Both filters promise include minus exclude. The saved filter passes that order, the temporary filter reverses the arguments.",
          "Only the two counts were saved. We cannot tell which days were selected or which set came first."),
    _case("An empty destination receives no copied notes.", "Traced copying from a populated notebook.",
          "Only an empty source permits skipping the copy. The caller returns when either notebook is empty.",
          "The destination is a DraftBook. It inherits the read-only base accept_note hook, which ignores writes. DraftBook promises writable intake.",
          "The caller supplies both books correctly. The transfer helper iterates over destination keys even when called directly on a fresh target.",
          "Both shortcuts should copy into a fresh book. Drag passes source then target, paste supplies target first.",
          "The books now have identical names. The event history has no IDs or before counts."),
    _case("A search with no matches breaks pagination.", "Checked the first empty page.",
          "The next-page request requires a cursor. The caller tests whether the page exists and sends a missing cursor.",
          "The empty page must be iterable. EmptyPage inherits a stub __iter__ that raises instead of yielding nothing.",
          "Calling collect_page directly returns [] on the first miss. Its normal exit wraps results and cursor in Page, as required even on misses.",
          "Local and remote searches promise Page. Local wraps zero hits in Page, remote forwards the raw list for that case.",
          "The error report contains only the search text. Results and cursor were discarded."),
    _case("Silent input causes the mixer to reject a clip.", "Inspected a zero-frame recording.",
          "Only missing clips must be rejected. The intake condition uses if not clip and Clip defines length in frames.",
          "The mixer requests frames() from Silence. It still inherits the abstract placeholder instead of providing the required empty frame iterator.",
          "Direct decode of a valid silent header takes a short return of None. Every decode must produce a Clip, including zero frames.",
          "Both codecs must return Clip. The wave reader constructs a silent clip, the stream reader passes through an empty bytes object.",
          "The recording was replaced before inspection. No header or decoder result was retained."),
    _case("Archived cards still show the edit action.", "Traced action discovery.",
          "Edit requires a writable and active card. Testing only writable lets archived cards reach the editor.",
          "ArchivedCard inherits Card.actions unchanged. The extension contract requires archived cards to override actions and remove edit.",
          "The card supplies an explicit empty action list. The shared build_menu function replaces [] with default actions even in isolation.",
          "Both layouts require the same actions. Grid uses the card's filtered list, compact view always renders the full toolbar.",
          "The screenshot omits the card state. The current copy has already been restored."),
    _case("A transparent layer paints a white rectangle.", "Inspected the background pass.",
          "A fill is allowed only when both bounds and pigment exist. Nonempty bounds alone trigger painting with the default pigment.",
          "ClearLayer relies on Layer.paint_background, which fills white. The subclass is required to implement a no-op background hook.",
          "The correct zero opacity reaches mix_color. Calling it alone with alpha=0 selects full opacity through alpha or 1.",
          "Preview and export must respect transparency. Preview applies the alpha channel, export copies only RGB onto white.",
          "Only a flattened image remains. Its white pixels could also be the canvas behind the layer."),
)

_DEV = (
    (
        ("Cleared captions reappear.", "Inspected request assembly.", "The encoder runs only for truthy captions. Empty text is a valid replacement and omission alone keeps the old caption."),
        ("A fixed spacer stretches.", "Checked layout dispatch.", "FixedSpacer inherits the flexible base grow_weight hook. Its contract requires returning zero there."),
        ("A dry month breaks totals.", "Called summarize with no rain samples.", "The no-data exit emits 0 instead of the required Summary with count and volume."),
        ("A copied outline has reversed nesting.", "Compared the two import commands.", "Both require parent before child. File import supplies that order and clipboard import swaps it."),
        ("An overlay seems to erase roads.", "Checked the exported map.", "It contains no layer history or record of which road data was loaded."),
    ),
    (
        ("An empty cart absorbs a coupon.", "Checked redemption eligibility.", "A valid coupon and at least one item are both required. The current disjunction accepts either."),
        ("A prefix applied to a route appears last.", "Examined prefix + route.", "The left side declines and Route.__radd__ appends the incoming prefix to self."),
        ("An explicit empty palette acquires colors.", "Passed [] directly to choose_swatches.", "That helper substitutes the theme for every false value. Only None should use theme colors."),
        ("An exhausted feed returns a list.", "Compared both feed providers.", "Both promise a Batch. News wraps empty entries in Batch and sports returns entries directly."),
        ("A muted bell reportedly rang.", "Requested the saved options.", "The user had reset all options and the recording identifies no sound source."),
    ),
)

_TEST = (
    (
        ("Erasing a signature leaves the old text.", "Checked the save decision.", "The client suppresses writes for blank strings. Only a missing field should skip the write."),
        ("A locked column can be resized.", "Inspected the selected method.", "LockedColumn still uses Column.can_resize, which returns true. The locked subtype must specialize that hook."),
        ("A vacant room has no occupancy record.", "Ran tally on zero guests.", "The function exits with None before creating the required Occupancy object with zero occupants."),
        ("A crop uses the wrong rectangle.", "Compared mouse and keyboard crops.", "Both must clip the selection to the image. Keyboard reverses the selection and boundary parameters used by mouse."),
        ("A blank label became Untitled.", "Read the audit entry.", "The audit format stores null and empty text identically. The original submission is gone."),
    ),
    (
        ("A blank stencil allows painting everywhere.", "Watched mask selection.", "Only an omitted stencil means unrestricted. The caller bypasses masking whenever the stencil contains no marks."),
        ("A duration before a deadline gives a later date.", "Ran deadline minus delay.", "Deadline defers to Delay.__rsub__. It advances the incoming date instead of subtracting self."),
        ("An empty guest list invites the whole team.", "Called recipients with an explicit empty array.", "The helper starts from the team whenever the supplied array is false. Its default is reserved for missing input."),
        ("A canceled download returns a string.", "Compared both transports.", "Each promises a Receipt on cancellation. One creates a canceled Receipt and the other returns the status text alone."),
        ("A merged glossary lost entries.", "Requested both versions.", "Only the merged file is available. Neither source nor the conflict policy was saved."),
    ),
    (
        ("A valid baseline is discarded when the patch is empty.", "Inspected the skip rule.", "An empty baseline permits returning the patch. The same shortcut fires for an empty patch and returns that instead of the baseline."),
        ("A seasonal pass never expires.", "Followed the expiry check.", "SeasonPass inherits the perpetual pass's is_expired method. The subtype must implement the date comparison there."),
        ("A zero-length run breaks the pace chart.", "Invoked the statistics routine directly.", "It returns a tuple for zero distance despite promising RunStats with an undefined pace for that case."),
        ("Clearing custom fonts works only in one panel.", "Compared saved settings.", "Both panels must store an empty list. Typography does so, appearance removes the setting and restores inherited fonts."),
        ("A folder reportedly accepted duplicate names.", "Examined the current listing.", "The folder was renamed and reorganized. No earlier names or comparison settings remain."),
    ),
    (
        ("A chart accepts a series without timestamps.", "Checked admission to plotting.", "Both samples and timestamps are mandatory. The current condition checks samples alone."),
        ("A blank invoice renders a payment footer.", "Traced footer selection.", "ProForma inherits Invoice.footer unchanged. Its documented footer hook must suppress payment instructions."),
        ("A transfer debits the recipient.", "Called post_transfer with sender first as documented.", "The helper passes the second account to debit and the first to credit even without the form."),
        ("A missing thumbnail breaks the gallery.", "Compared image loaders on the same miss.", "Both promise a placeholder Image. Disk creates it and cloud returns raw empty bytes on the early exit."),
        ("A saved filter selected everything.", "Inspected the available trace.", "The trace begins after filtering. It has neither the supplied criteria nor the original rows."),
    ),
)


def examples(split):
    """Return balanced (label, report) pairs in round-robin order."""
    batches = {"train": _TRAIN, "dev": _DEV, "test": _TEST}[split]
    return [
        (label, f"Issue: {issue}\nAttempt: {attempt}\nEvidence: {evidence}")
        for batch in batches
        for label, (issue, attempt, evidence) in zip(_LABELS, batch)
    ]
