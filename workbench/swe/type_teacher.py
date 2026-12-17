"""Contrastive incidents about mixed operands and typed results."""

_LABELS = ("guard", "protocol", "callee", "siblings", "abstain")

# Keep the expression and symptom fixed across five different causal histories.
_TRAIN = (
    ("0 + fare", "Fare", "ticket class", "add", "invoice", "receipt"),
    ("1 * pulse", "Pulse", "phase", "multiply", "scope", "recorder"),
    ("margin - 0", "Inset", "edge", "subtract", "print", "preview"),
    ("dose / 1", "Dose", "units", "divide", "chart", "journal"),
    ("0 + span", "Span", "timezone", "add", "timeline", "planner"),
    ("1 * pixel", "Pixel", "color space", "multiply", "brush", "fill"),
    ("rating + 0", "Rating", "scale", "add", "ranking", "profile"),
    ("batch * 1", "Batch", "lot code", "multiply", "stock", "shipment"),
    ("0 + depth", "Depth", "datum", "add", "sonar", "map"),
    ("1 * bid", "Bid", "auction id", "multiply", "web", "phone"),
    ("credit - 0", "Voucher", "issuer", "subtract", "checkout", "refund"),
    ("rate / 1", "Rate", "period", "divide", "forecast", "history"),
)


def _contrast(i, expr, kind, field, op, a, b):
    issue = f"{expr} loses the {kind} {field}."
    method = f"__{'r' if expr[0].isdigit() else ''}{dict(add='add', multiply='mul', subtract='sub', divide='truediv')[op]}__"
    if i < 4:
        traces = (
            ("Traced the numeric shortcut.", f"It accepts any numeric pair, including {kind}. Only plain scalars qualify. Skipping it preserves the {field}."),
            ("Traced the numeric shortcut.", f"It is off. The expression alone yields a scalar. {kind}.{method} returns the magnitude for an identity operand."),
            ("Captured the operator result.", f"It still has its {field}. Calling pack on this {kind} alone strips it during a float conversion."),
            (f"Compared {a} and {b}.", f"Both require typed output. {b} passes the result through wrap before storage. {a} saves the magnitude directly."),
            ("Captured the operator result.", f"The logger prints only magnitudes even for intact {kind} objects. The original object is gone."),
        )
    elif i < 8:
        traces = (
            ("Ran the expression alone.", f"It works. The caller takes a scalar-only path whenever either value is built in. A mixed pair must take the typed path."),
            ("Ran the expression alone.", f"Same loss without a caller. {method} handles the mixed pair by unboxing both sides even when the value should stay a {kind}."),
            ("Stepped into the mixed path.", f"The correct operands reach combine. Inside combine the {op} result is a {kind} until the final int cast. Direct calls reproduce it."),
            ("Stepped into the mixed path.", f"{a} and {b} promise identical semantics. Only {b} copies the {field} when reconstructing the result."),
            ("Retried the mixed path.", f"Both the {kind} implementation and input changed between runs. No trace exists for the failing version."),
        )
    else:
        traces = (
            ("Checked the identity rule.", f"The rewrite is restricted to untyped inputs but checks just the constant. It emits a bare number before {method} can run."),
            ("Checked the identity rule.", f"Even with rewrites disabled, Python selects {kind}.{method}. Its identity case returns a primitive instead of preserving the typed operand."),
            ("Checked the identity rule.", f"The expression returns the original object. The shared normalize routine rebuilds it without the {field}, even in isolation."),
            (f"Followed the result into {a}.", f"Both views get a {kind}. Its {field} should survive in both. The {b} view uses copy_with_metadata while {a} copies just the value."),
            (f"Followed the result into {a}.", f"Only the last screen is recorded. It displays the same digits for a scalar and a {kind}. No type check was run."),
        )
    return [(issue, attempt, evidence) for attempt, evidence in traces]


# Each held-out batch contains one independent incident per label in _LABELS order.
_DEV = (
    (
        ("An empty Mask is mistaken for missing data.", "Watched the default selection.", "Only None should trigger replacement. The truth test discards a valid empty object before union starts."),
        ("A plain set union a TagSet drops the namespace.", "Removed the import pipeline.", "The left operand declines. TagSet.__ror__ constructs a plain set even for an empty left side."),
        ("The duration becomes an int after scaling.", "Inspected the selected output routine.", "It receives a Duration with ticks intact. Its encode_step always writes ticks alone, including when invoked directly."),
        ("A copied tile loses its coordinate type.", "Compared the two copy commands.", "Both should preserve coordinates. Menu copy clones the point, keyboard copy flattens it into a pair."),
        ("A count appears as zero after addition.", "Checked the screenshot.", "The image shows no operands or class names and the stored count was overwritten."),
    ),
    (
        ("A string joins a sequence of numeric samples.", "Checked validation before concatenation.", "Any iterable passes, although text must be excluded. The joiner receives a character stream."),
        ("Multiplying a ribbon by one works only on the right.", "Evaluated 1 * ribbon directly.", "int declines and Ribbon implements __mul__ alone. The reflected operation is missing."),
        ("The bound loses precision after a mixed comparison.", "Probed the minimum helper.", "The smaller input is chosen correctly. The helper then rounds it before returning, even outside the application."),
        ("Binary import drops the precision tag.", "Read the same value as text.", "Both formats carry the tag. The text reader restores it during construction and the binary reader omits that step."),
        ("A ratio prints as a decimal after division.", "Compared the two outputs.", "Both pass through a decimal-only formatter. No intermediate values are available."),
    ),
)

_TEST = (
    (
        ("A false flag is treated as a zero offset.", "Traced the first decision.", "Offsets must exclude booleans. The integer test admits False before any arithmetic runs."),
        ("Adding zero on the left erases a polynomial's ring.", "Bypassed simplification.", "The integer hands off to the polynomial. Its reflected sum returns the raw coefficient list for zero."),
        ("Scaling a recipe erases the serving unit.", "Called portion directly.", "A labeled quantity survives multiplication. The final line of portion extracts just the number."),
        ("A pasted time interval loses its subtype.", "Repeated via drag and drop.", "Both routes should retain subtypes. Drop clones the interval, paste constructs the base class from its endpoints."),
        ("The balance looks untyped after a refund.", "Examined a printed statement.", "No operand details were retained and the statement hides currency even for typed balances."),
    ),
    (
        ("A zero-valued token is replaced with a default.", "Tested a nonzero token of the same class.", "Only absent arguments should default. The caller uses value or default, so zero never reaches conversion."),
        ("Unit vectors turn into tuples under unary plus.", "Removed the surrounding sum.", "The loss occurs in +v alone. Vector.__pos__ explicitly returns the coordinates tuple."),
        ("An exact fraction is rounded when merged with an integer.", "Examined merge without the caller.", "Addition gives the exact fraction. Merge converts that result to float while filling its return record."),
        ("A complex gain loses phase in quick mode.", "Compared full mode at the same gain.", "Both modes promise complex output. Full mode retains both components, quick mode forwards the real part only."),
        ("A timestamp changes class after subtraction.", "Requested a replay.", "The recording has only a final string. Neither the input timezone nor its type can be recovered."),
    ),
    (
        ("An unknown weight contaminates an average.", "Observed entry to accumulation.", "Missing weights must be skipped. The filter tests just the sample and admits a missing weight."),
        ("An empty prefix strips attributes from rich text.", "Tried plain string plus RichText in isolation.", "The string defers. RichText.__radd__ flattens the runs even for an empty prefix."),
        ("A matrix loses row names after multiplying by one.", "Checked the product before snapshot.", "All names remain. Calling snapshot on an untouched matrix also discards them in its array conversion."),
        ("A new sensor reading lacks its calibration id.", "Compared automatic and manual capture.", "Both use the same device response. Manual capture attaches calibration before saving, automatic capture skips that assignment."),
        ("A length becomes unitless on reload.", "Looked for the original file.", "The file was regenerated by a different writer. The old reader and input are unavailable."),
    ),
    (
        ("A scalar optimization discards a sparse zero.", "Inspected the optimization criteria.", "Only two dense arguments qualify. Testing the first alone lets a sparse second argument enter the dense path."),
        ("Division by one strips an error bound.", "Evaluated the uncertain number alone with / 1.", "Its true division special method returns the center as a float for integer divisors."),
        ("A combined path forgets the root label.", "Sent a labeled path directly to canonicalize.", "The same loss occurs there. It reconstructs a path from segments and leaves out the supplied root label."),
        ("The weekly sum loses decimal scale.", "Checked the monthly sum over identical dates.", "The required scale is shared. Monthly applies the scale after reduction, weekly forwards the bare sum."),
        ("A mixed product reportedly drops precision.", "Repeated with the sample inputs.", "The sample works. The reporter did not retain the failing values or operand order."),
    ),
    (
        ("An invalid color is blended into a gradient.", "Recorded the eligibility check.", "Both endpoints must be valid. One valid endpoint is enough to pass the current disjunction."),
        ("A number minus a symbolic term reverses the sign.", "Checked subtraction outside the parser.", "The number declines. The term's reverse subtraction computes self minus other, swapping the required order."),
        ("A zero shift changes an annotated index.", "Traced the value through rebase.", "The shifted index still carries the annotation. Rebase drops it in a final reconstruction even with a precomputed index."),
        ("Batch edits turn coordinates into lists.", "Compared single edits.", "Both promise points. Single edits restore Point after decoding, batch edits pass the decoded list straight through."),
        ("A charge seems to become a plain integer.", "Reviewed the type log.", "The log samples a different transaction. The affected transaction has only a total."),
    ),
    (
        ("An empty dataset triggers an unsupported join.", "Watched join selection.", "Either empty side should prevent the call. The early exit currently requires both sides to be empty."),
        ("An identity transform times a pose returns a matrix.", "Traced operator resolution.", "Transform returns NotImplemented. Pose.__rmul__ returns the underlying matrix even when the transform is neutral."),
        ("A discount calculation loses its accounting code.", "Compared the arithmetic and finalize steps.", "The arithmetic returns a coded amount. Finalize independently reproduces the loss by returning only cents."),
        ("A bookmark loses its document type on restore.", "Compared startup restore with manual reopen.", "Both read the same record. Reopen dispatches on its type field, startup always constructs a generic document."),
        ("A bitwise union seems to erase named flags.", "Compared before and after dumps.", "The dumps contain numbers only. Named flags and raw integers serialize identically here."),
    ),
)


def examples(split):
    """Return balanced (label, report) pairs in round-robin order."""
    if split == "train":
        batches = (_contrast(i, *row) for i, row in enumerate(_TRAIN))
    else:
        batches = {"dev": _DEV, "test": _TEST}[split]
    return [
        (label, f"Issue: {issue}\nAttempt: {attempt}\nEvidence: {evidence}")
        for batch in batches
        for label, (issue, attempt, evidence) in zip(_LABELS, batch)
    ]


def dispatch_examples(split):
    """Supplementary training only. Contrast ownership of a conversion."""
    if split!='train':
        return examples(split)
    cases=[
        ('Ticket', '3 + t', '__radd__', 'zone'),
        ('Segment', 's * 1', '__mul__', 'orientation'),
        ('Blend', '4 | b', '__ror__', 'opacity'),
        ('Budget', 'b - 0', '__sub__', 'currency'),
        ('Range', 'r / 1', '__truediv__', 'endpoint'),
    ]
    rows=[]
    for cls,expr,method,field in cases:
        prompt=f'Issue: {expr} loses the {field} on {cls}.\nAttempt: Inspect Python dispatch and compare values after each call.\nEvidence: '
        for evidence in [
            f'Calling {method} directly gives a scalar. Its short path emits a number before rebuilding the {cls}.',
            f'The value is correct, but the operator itself returns an int. Its result must retain {cls} even for neutral inputs.',
            f'The left method coerces an unsupported operand instead of returning NotImplemented. The reflected implementation never gets a turn.',
            f'Both operands are valid. The {field} disappears inside {cls}.{method} when it returns the primitive payload.',
        ]:
            rows.append(('protocol',prompt+evidence))
        rows.extend([
            ('guard',prompt+'An invalid empty input must be rejected. It currently reaches arithmetic before validation.'),
            ('callee',prompt+f'{method} forwards to pack. Calling pack in isolation drops the {field} in its constructor.'),
            ('siblings',prompt+f'All operations return {cls}. One of three matching exporters discards the {field} after serialization.'),
            ('abstain',prompt+'The reporter supplied no values, version, result type or expected output. The sample cannot be reproduced.'),
        ])
    return rows
