"""Synthetic fault-localization traces. Each row describes a separate incident."""

# Training scenarios use several ways of recording the same diagnostic steps.
_TRAIN = {
    "guard": """
receipt sent|void sale|mailer|queues a message
thumbnail created|hidden photo|image worker|starts resizing
cache filled|private request|disk backend|writes a file
badge shown|inactive profile|compact renderer|paints the badge
reminder delivered|muted event|phone notifier|schedules an alert
row exported|deleted entry|sheet writer|appends cells
task dispatched|paused job|remote worker|opens a session
empty page printed|blank section|booklet printer|feeds paper
reward granted|expired coupon|loyalty handler|adds points
preview fetched|blocked link|card builder|downloads a title
alarm sounded|ignored reading|audio monitor|plays a tone
folder scanned|excluded path|recursive crawler|lists children
item indexed|draft post|full text sink|tokenizes the body
clip played|disabled track|stream player|decodes samples
fee applied|waived booking|premium calculator|charges a flat fee
count increased|duplicate vote|live tally|increments the counter
""",
    "protocol": """
price|plus|0|Money|currency
length|times|1|Distance|units
signal|divided by|1|Wave|sample rate
score|minus|0|Estimate|confidence
offset|plus|0|Vector|axes
quota|times|1|Allowance|expiry
weight|minus|0|Mass|precision
gain|times|1|Ratio|scale
balance|plus|0|Credit|ledger id
interval|divided by|1|Duration|resolution
angle|minus|0|Rotation|frame
area|times|1|Surface|dimensions
cost|plus|0|Quote|source
reading|minus|0|Measurement|uncertainty
capacity|divided by|1|Volume|unit system
speed|times|1|Velocity|direction
""",
    "callee": """
border grows|repaint|layout|adds padding to stored width
menu repeats|reopen|populate|appends to the previous item list
labels drift|zoom reset|position|shifts existing coordinates
volume fades|resume|mix setup|halves the saved output gain
path lengthens|remount|resolve|prefixes the resolved path
colors darken|theme reload|shade|scales the last palette
timer slows|restart|configure|doubles the current delay
events fire twice|reconnect|bind|registers another listener
prefix repeats|locale change|format|prepends to the rendered title
queue expands|wake|seed|extends the surviving queue
plot shrinks|resize|fit|rescales the cached bounds
summary grows|refresh|aggregate|adds rows to the old total
indent deepens|document reload|style|increments the computed inset
tiles multiply|scene reset|build|retains and extends the tile array
pitch rises|device change|tune|transposes the adjusted notes
deadline slips|retry|schedule|adds grace to the previous deadline
""",
    "siblings": """
spaces survive|paste|typing|trim text
case differs|bulk import|single import|fold keys
date shifts|compact view|detail view|convert to local time
slashes double|relative link|absolute link|collapse separators
tax differs|express order|standard order|round each line
subtitle missing|portrait mode|landscape mode|copy captions
order changes|keyboard sort|toolbar sort|break ties by name
limit exceeded|drag|arrow key|clamp position
name mangled|quoted field|plain field|decode escapes
empty tag remains|mobile edit|desktop edit|drop blank tags
fraction missing|inline display|popup display|retain decimals
markup leaks|reply|forward|escape text
rows repeat|backward paging|forward paging|exclude the cursor row
header stale|swipe|button click|update the heading
timestamp absent|archive download|direct download|preserve file times
contrast low|grid mode|list mode|apply the chosen palette
""",
    "abstain": """
sync stalled|replayed the request|only the start time was logged
printer silent|changed the driver|the queue was cleared before inspection
search misses a title|rebuilt the index|the original query is unavailable
unexpected zero|inspected the sum|the log hides operand types and values
double charge reported|checked retries|only one receipt is available and it lacks an order id
wrong font|opened a clean session|the original theme is unknown
stale avatar|disabled caching|the image changed upstream during the run
extra alert|reviewed notification logs|the logs omit event ids
blank route|tried both menus|neither reproduced the report
wrong color|compared screenshots|they show different documents
file truncated|increased buffer size|the source file was replaced too
missing column|checked the reader|only the final table survived
repeated note|recorded playback|the input stream was unavailable
late delivery|compared clocks|one machine has no timestamps
incorrect total|reviewed rounding|the amounts were redacted
empty folder|traced the refresh|the trace ends before the directory read
""",
}


def _training(label, i, row):
    if label == "guard":
        issue, condition, consumer, action = row
        return (
            f"{issue} for a {condition}.",
            ("Checked the input flag.", "Stepped through both handlers.",
             "Replayed the original input.", "Compared the dispatch paths.")[i % 4],
            (f"The base handler skips a {condition}. The {consumer} overrides it and {action} before checking.",
             f"Both see the {condition} flag. The base stops there. Its replacement, the {consumer}, immediately {action}.",
             f"The default consumer returns on this flag. The specialized {consumer} replaces that method and {action} unconditionally.",
             f"The {consumer} bypasses its parent's stop check for a {condition} and {action} even with the flag set.")[i % 4],
        )
    if label == "protocol":
        name, op, value, kind, field = row
        return (
            f"The {name} {op} {value} loses its {field}.",
            ("Disabled simplification.", "Traced operator dispatch.", "Compared with direct arithmetic.")[i % 3],
            (f"The full operation builds {kind}. The shortcut sees a wrapped {value} equal to scalar {value} and returns the raw left number.",
             f"Equality with {value} sends a {kind} operand through the scalar fast path. It returns an int before the overload runs.",
             f"Direct dispatch promotes the result to {kind}. Folding by value alone treats typed {value} like a primitive and leaves a float.")[i % 3],
        )
    if label == "callee":
        issue, event, routine, action = row
        return (
            f"After each {event} the {issue}.",
            ("Counted calls.", "Reused one instance with identical input.", "Compared with a fresh object.")[i % 3],
            (f"One call per {event}. Inside {routine}, setup {action} every time.",
             f"Inputs stay fixed. Each invocation of {routine} during {event} {action}.",
             f"First setup is correct. On reuse, {routine} runs once and {action} again.")[i % 3],
        )
    if label == "siblings":
        issue, first, second, rule = row
        return (
            f"{issue} with {first}.",
            f"Compared {first} and {second} on identical data.",
            (f"Both routes must {rule}. Only {second} does so before handing off to the shared sink.",
             f"Entry values match. The {second} branch calls the helper to {rule}, while {first} passes through unchanged.",
             f"The two paths promise the same output. Instructions to {rule} appear in {second} alone.")[i % 3],
        )
    return tuple(part.capitalize() + "." for part in row)


# Held-out reports are written individually with separate subjects and wording.
_DEV = {
    "guard": [
        ("A retired sensor still emits pulses.", "Followed the retired bit into the adapter.", "The generic poller exits when set. The pulse subclass replaces poll and reads the port regardless."),
        ("Disconnected guests appear in the roster.", "Inspected the last roster pass.", "The parent visitor stops at disconnected guests. The team visitor overrides visit and adds them first."),
    ],
    "protocol": [
        ("Multiplying by a unit-valued polynomial produces a plain integer.", "Forced normal multiplication.", "The result is a polynomial until reduction replaces any factor equal to one with an implicit scalar identity."),
        ("Combining a count with a zero complex increment drops the imaginary component type.", "Watched addition.", "The accumulator returns the count on equality to zero. Invoking addition explicitly promotes it to complex."),
    ],
    "callee": [
        ("The watermark gets fainter after every orientation change.", "Held opacity settings fixed.", "A fresh stamp looks correct. The initializer applies opacity to its own last alpha on every orientation change."),
        ("Reopening a workshop creates more seats each time.", "Counted enrollment records.", "Enrollment stays constant. The seating routine runs once per open and extends yesterday's generated seat list."),
    ],
    "siblings": [
        ("Library codes lose leading zeros on checkout by scan.", "Used the same code with manual checkout.", "Both inputs arrive as text. The scan branch parses an integer while manual entry preserves the required string."),
        ("Bookmarks ignore language selection in the sidebar.", "Opened one via the command bar.", "The bar passes the current locale into navigation. The parallel sidebar branch supplies the default."),
    ],
    "abstain": [
        ("A parcel appears twice on arrival.", "Compared the two labels.", "They share a destination but the tracking numbers are obscured. No intake history remains."),
        ("A diagram goes blank when rotated.", "Repeated the rotation locally.", "The diagram stayed visible. The report omits the original file and graphics settings."),
    ],
}

_TEST = {
    "guard": [
        ("An archived channel receives a digest.", "Checked channel metadata at delivery.", "Archive status is true. The ordinary sender returns there. Its weekly subclass implements send from scratch and queues delivery immediately."),
        ("The express lift stops on a closed floor.", "Traced floor selection.", "Standard selection rejects closed floors. The express implementation replaces selection and accepts the first matching floor without reading closure state."),
        ("Frozen cells still change during fill.", "Logged the cell visitor.", "Frozen is set on entry. The parent visit would finish immediately, but the replacement fill visitor assigns the value on entry."),
        ("A hidden constellation gets a legend entry.", "Followed the visibility flag.", "Base collection ignores invisible objects. The star collector has its own implementation that records every object even when visibility is false."),
    ],
    "protocol": [
        ("A one-valued tensor times a scalar yields a scalar.", "Bypassed expression reduction.", "Multiplication produces the expected tensor. Reduction discards any operand comparing equal to one before shape dispatch."),
        ("Adding an empty time delta to a numeric epoch leaves a number.", "Called the reflected add method directly.", "It creates an instant. The optimizer returns the epoch untouched when the delta compares equal to zero."),
        ("Division by a rational representing one loses exact arithmetic.", "Examined the quotient type.", "The normal divide method constructs a rational. The evaluator hands back the integer dividend whenever the divisor equals one."),
        ("Subtracting a zero dual number leaves a float.", "Traced derivative propagation.", "Ordinary subtraction promotes both operands. An early equality check removes the typed zero before the dual method is reached."),
    ],
    "callee": [
        ("Every return to the aquarium doubles the fish.", "Counted tank load events.", "One per visit. Tank setup repopulates the retained school by appending the entire species manifest each time."),
        ("The map legend migrates east on each projection reload.", "Compared the original coordinates.", "They never change. Projection setup translates the previously projected legend instead of starting at its anchor."),
        ("Each reconnection adds another nesting level to the envelope.", "Captured the outgoing payload before transport.", "Connection setup wraps its saved envelope on every invocation. A new connection object produces exactly one layer."),
        ("The rehearsal tempo accelerates after each rewind.", "Checked the score and rewind count.", "One rewind reaches one initialization. It multiplies the already adjusted tempo by the same speed factor again."),
    ],
    "siblings": [
        ("Folded sections disappear from the outline when jumping by number.", "Jumped to the same section by title.", "Both jumps should expand ancestors. Only title lookup performs expansion before selecting the node."),
        ("The alternate calendar forgets holidays on year advance.", "Compared year advance with year retreat.", "Both compute the right year. Retreat merges the holiday set, advance forwards bare dates to the same painter."),
        ("A reservation changed by kiosk skips the waiting list.", "Compared an identical change by phone.", "The two branches share a queue policy. Phone changes invoke queue reconciliation while kiosk changes commit directly."),
        ("Pinned recipes sink after sorting by preparation time.", "Repeated with ingredient count as the sort key.", "Pins must always lead. The ingredient comparator ranks pinned rows first while the time comparator only compares minutes."),
    ],
    "abstain": [
        ("A lighthouse icon blinks twice at startup.", "Reviewed the recording frame by frame.", "Two flashes are visible. Neither the source animation nor startup events were recorded."),
        ("A batting average turns into an integer.", "Checked the displayed value against the export.", "Both show one. The export shares the display formatter and the raw result was discarded."),
        ("Some ballots vanish after a recount.", "Compared before and after totals.", "The reports cover different districts and contain no individual records."),
        ("The train timetable differs between two terminals.", "Compared their displayed departure boards.", "One photo has no capture time. The schedule revision for either terminal is unknown."),
    ],
}


def examples(split):
    """Return balanced (label, report) pairs in round-robin order."""
    if split == "train":
        groups = {
            label: [_training(label, i, line.split("|"))
                    for i, line in enumerate(rows.strip().splitlines())]
            for label, rows in _TRAIN.items()
        }
    else:
        groups = {"dev": _DEV, "test": _TEST}[split]
    assert len({len(rows) for rows in groups.values()}) == 1
    return [
        (label, f"Issue: {issue}\nAttempt: {attempt}\nEvidence: {evidence}")
        for batch in zip(*groups.values())
        for label, (issue, attempt, evidence) in zip(groups, batch)
    ]
