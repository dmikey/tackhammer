"""Synthetic matched reports for choosing a repair site from available evidence."""

_LABELS = ("guard", "abstain", "callee")

_TRAIN = (
    (
        "The dashboard should hide the trend when only one reading exists.",
        "Traced render_card into slope.",
        "render_card sends a singleton to slope before counting points. The fit requires two readings.",
        "I found the call in render_card. The snapshot omits the series and the trend.",
        "slope documents None for one point. Running slope([7]) alone divides by zero.",
    ),
    (
        "Leave the avatar plain for accounts without a badge.",
        "Checked how profile calls draw_badge.",
        "At the call site badge is None. profile still invokes draw_badge, which takes a loaded icon.",
        "The profile screenshot shows a broken image. I couldn't tell which asset failed.",
        "draw_badge accepts None as a no-op. On a fresh canvas draw_badge(None) paints a square.",
    ),
    (
        "Reject a negative page count without crashing the spooler.",
        "Read submit and reserve_pages.",
        "reserve_pages expects an unsigned count. submit passes -3 and checks the sign on return.",
        "The spooler log ends at submit. No job payload or exception was retained.",
        "reserve_pages(-3) overflows even outside submit. Its API specifies a rejection result for negatives.",
    ),
    (
        "Skipping a reminder should leave the next alert unset.",
        "Looked into snooze and next_alert.",
        "snooze forwards the skip marker to next_alert as a duration. Only positive intervals are allowed there.",
        "The report mentions snooze, but doesn't say which option was tapped or when the alert fired.",
        "The skip marker is supported by next_alert. Passing it straight to that function schedules midnight.",
    ),
    (
        "A zero-width panel should defer thumbnail generation.",
        "Walked the layout path from refresh to scale_to.",
        "refresh calls scale_to with width 0 while collapsed. The scaler requires a positive target.",
        "Width is logged after expansion only. The earlier scale_to arguments are unknown.",
        "In a standalone run scale_to(image, 0) allocates a pixel instead of returning its documented deferred status.",
    ),
    (
        "Don't add a separator after the last breadcrumb.",
        "Inspected trail and join_next.",
        "trail invokes join_next after exhausting the iterator. join_next assumes a successor exists.",
        "The ticket includes the route but neither rendered markup nor a trace of the final iteration.",
        "join_next('Home', None) yields 'Home /' by itself. The API explicitly treats None as the end of the trail.",
    ),
    (
        "An unassigned desk should appear as available.",
        "Followed seat_label down to owner_name.",
        "owner_name takes an employee record. seat_label calls it with a vacant desk's null occupant.",
        "The seating chart is stale. There is no capture of the occupant or the computed label.",
        "owner_name is responsible for mapping null to Available. A direct call with null returns Unknown.",
    ),
    (
        "An empty archive should produce an empty manifest.",
        "Reviewed unpack and read_index.",
        "unpack tries read_index on a zero-byte stream before the size check. The reader needs a header.",
        "I only have the archive name and a generic import error. The byte count wasn't recorded.",
        "read_index supports zero-byte streams but raises EOF when invoked on one without unpack.",
    ),
    (
        "Disable the seek bar for live broadcasts.",
        "Checked update_controls and seek_range.",
        "update_controls supplies an infinite duration to seek_range before checking live mode. The range needs a finite end.",
        "The player log records a reconnect. It doesn't include duration or control state.",
        "seek_range promises an empty range for infinity. With only that argument it returns a full range.",
    ),
    (
        "No selected rows should mean no bulk action.",
        "Stepped through apply_batch and build_request.",
        "apply_batch hands [] to build_request, whose first required field comes from row zero.",
        "The trace names both functions but omits the selection and outbound request.",
        "build_request([]) generates an all-rows request in isolation despite the specified empty-selection no-op.",
    ),
    (
        "Ignore a color override if the value is whitespace.",
        "Read theme_merge and parse_color.",
        "theme_merge checks raw length and passes three spaces to parse_color. The parser requires a color token.",
        "The report shows the final color only. I couldn't recover the override string.",
        "Whitespace is defined as unset in parse_color. Parsing three spaces alone returns black.",
    ),
    (
        "A missing tax region should keep the estimate pending.",
        "Examined estimate and rate_for.",
        "estimate requests rate_for before establishing a region. The lookup requires a region code and receives null.",
        "The receipt has no region column. It doesn't show what estimate sent to rate_for.",
        "rate_for(None) returns zero even with the checkout bypassed. Its contract calls for Pending on null.",
    ),
    (
        "Don't interpolate across duplicate timestamps.",
        "Compared the cursor path with blend.",
        "blend needs distinct endpoints. cursor passes the same timestamp twice before checking the gap.",
        "The recording shows a jump but has no timestamps or blend output.",
        "For equal times blend should pick the later sample. Calling it separately on that pair produces NaN.",
    ),
    (
        "A draft with no slug should have no public link.",
        "Read draft_view and permalink.",
        "draft_view passes an unset slug into permalink. That formatter only handles published slugs.",
        "The screenshot cuts off the address. The draft metadata wasn't attached.",
        "permalink accepts an unset slug and should return None. Invoked alone it builds '/posts/None'.",
    ),
    (
        "Out-of-range ratings should display as unrated.",
        "Inspected review_tile and stars.",
        "review_tile sends 6 to stars before validation. The widget takes integers from 1 through 5.",
        "The screenshot shows a blank tile. The stored score and widget response are unavailable.",
        "stars(6) draws six stars on its own. The widget specifies an unrated state for all out-of-range scores.",
    ),
    (
        "Skip audio normalization for silent clips.",
        "Followed process_clip into gain_for.",
        "The measured peak is zero when process_clip calls gain_for. Its logarithm requires a positive peak.",
        "The recording sounds quiet. There is no peak measurement or gain trace.",
        "gain_for(0) returns infinity in isolation even though silence is defined to use unity gain.",
    ),
    (
        "If the locale is absent, keep the original wording.",
        "Checked the handoff from compose to translate.",
        "compose dispatches to translate with no locale. The translator requires a language tag.",
        "Only the translated text was saved. Neither source text nor locale survived.",
        "translate('Hi', None) returns an empty string in a direct call. None is documented to preserve the text.",
    ),
    (
        "An unmatched search should clear the highlighted result.",
        "Reviewed find_next and highlight.",
        "find_next passes the miss index -1 to highlight before branching. highlight needs a valid offset.",
        "The report lists the query but omits document contents and resulting selection.",
        "highlight(-1) selects the final character even outside search. The widget defines -1 as clear.",
    ),
)

_DEV = (
    (
        "The map should stay put if a pin lacks coordinates.",
        "Checked focus_pin and pan_to.",
        "focus_pin requests pan_to with longitude missing. The camera expects both coordinates.",
        "A screen capture shows a camera jump but doesn't identify the pin or target location.",
        "pan_to accepts partial positions as a no-op. Given latitude alone on a fresh map it resets longitude to zero.",
    ),
    (
        "Don't pack a parcel when its weight is unknown.",
        "Read dispatch and choose_box.",
        "dispatch passes a null weight to choose_box before weighing. The selector takes a measured mass.",
        "The dispatch record lists a carton size. It has no scale reading or selector trace.",
        "choose_box(None) picks Small without any dispatch code involved. Its specified null result is Hold.",
    ),
    (
        "A calendar with no events should show no date span.",
        "Looked at month_header and bounds.",
        "month_header calls bounds on [] before checking for events. The reducer assumes a first date.",
        "The header looks wrong in the screenshot. The event list is offscreen.",
        "bounds([]) returns today's date in a standalone shell. Empty input is supported and should yield no span.",
    ),
    (
        "Leave the progress indicator indeterminate when total bytes are zero.",
        "Followed download_tick into percent.",
        "download_tick sends total=0 to percent before checking the length. The denominator must be positive.",
        "Only the bytes received were logged. The total and percent result are missing.",
        "percent(0, 0) reports completion by itself. Its documented zero-total result is indeterminate.",
    ),
    (
        "A missing cover should leave the book spine visible.",
        "Reviewed paint_book and overlay_cover.",
        "paint_book calls overlay_cover with an unloaded texture. The overlay requires a ready bitmap.",
        "The image shows a blank spine. Texture readiness and the draw sequence weren't captured.",
        "overlay_cover promises to preserve the base when the texture is missing. On a sample bitmap it clears the base with null.",
    ),
    (
        "Ignore a trailing comma in the recipient list.",
        "Checked split_addresses and mailbox.",
        "split_addresses feeds the final empty token to mailbox. The decoder accepts nonempty tokens only.",
        "The error says recipient rejected. The original list and failed token are unavailable.",
        "mailbox('') raises when run separately. The decoder explicitly supports empty tokens as skipped entries.",
    ),
    (
        "A disconnected meter should show a dash.",
        "Inspected poll and format_reading.",
        "poll forwards the offline sentinel into format_reading, which takes numeric measurements only.",
        "The device log stops after polling starts. No connection state or display value follows.",
        "format_reading maps the offline sentinel to a dash by contract. Passing that sentinel directly prints zero.",
    ),
    (
        "A one-person team should skip pairing.",
        "Read schedule_round and make_pairs.",
        "make_pairs requires at least two players. schedule_round calls it while the roster still has just one.",
        "The schedule export is empty. I don't have the roster or pairing output.",
        "make_pairs(['Jo']) pairs Jo with herself in a direct call. Its singleton rule specifies an empty list.",
    ),
)


def examples(split):
    for issue, attempt, *observations in {"train": _TRAIN, "dev": _DEV}[split]:
        for label, evidence in zip(_LABELS, observations):
            yield label, f"Issue: {issue}\nAttempt: {attempt}\nEvidence: {evidence}"
