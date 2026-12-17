"""Independent Python debugging observations grouped by scenario."""

_LABELS = ("guard", "protocol", "callee", "siblings", "abstain")

_TRAIN = (
    (
        "The request handler rejects offset 0 before fetching records. Only negative offsets are invalid.",
        "PageCursor inherits Cursor.__bool__, which treats position zero as invalid. A page cursor is valid at the first record.",
        "The handler forwards 0 unchanged. Running seek_page(0) in isolation skips the first page because it adds one.",
        "The two pagination routes share zero-based offsets. Search forwards 0 while browse increments it before fetching.",
        "The first page looks short. The trace lacks both the requested offset and the number of available records.",
    ),
    (
        "A newline ends a frame. The receive loop exits on a blank line before delivering the valid empty frame.",
        "LineReader.__next__ returns StopIteration as a value at EOF. Python's iterator contract requires raising it.",
        "The reader supplies the full frame. Even outside the loop, trim_frame removes leading spaces along with the terminator.",
        "Socket and file readers promise identical frames. One strips CRLF while the other strips just LF and leaves CR.",
        "The packet capture ends mid-frame. There is no record of the remaining bytes or the reader's output.",
    ),
    (
        "The billing endpoint checks amount > 0 before issuing a receipt, excluding allowed zero-cost purchases.",
        "Money.__add__ raises TypeError for unfamiliar operands, preventing a voucher's reflected addition from handling the pair via NotImplemented.",
        "The exact Decimal reaches tax_due. A standalone tax_due call also rounds each item before summing despite invoice-level rounding.",
        "Checkout and renewal use the same fee schedule. Checkout passes cents, renewal passes dollars to the cents API.",
        "Only the invoice total was retained. Item prices, discounts and the applicable tax rate are missing.",
    ),
    (
        "The archive command accepts every name starting with docs, including docs_old. Selection requires docs as a whole path component.",
        "ArchivePath inherits object.__str__ but supplies no __fspath__. os.fspath requires the path protocol for this wrapper.",
        "The writer hands over the nested path intact. Calling member_name alone drops all parent directories via basename.",
        "Drag import preserves directory names. Menu import flattens the same tree although both actions promise to preserve it.",
        "Two entries share a filename. The report omits their directories and the original archive index.",
    ),
    (
        "The scheduler fires only when now > deadline. Equality is due too, and the callback never runs on the exact tick.",
        "Deadline.__lt__ compares display strings. heapq relies on this type's ordering to put the earliest instant first.",
        "The task supplies UTC values. elapsed_seconds alone returns 60 for a day and a minute because it reads timedelta.seconds.",
        "Scheduled and immediate retries honor the same delay setting. Scheduled retries convert milliseconds to seconds, immediate retries pass raw milliseconds.",
        "The job log shows a late completion but lacks start time, queue delay and duration.",
    ),
    (
        "Before any lookup the view bypasses the cache for falsey keys, even though the empty tuple is a valid key.",
        "CacheKey defines value equality but retains identity hashing. Equal key objects must hash alike for dict lookup.",
        "The lookup passes distinct keys. A direct call to encode_key maps both to the same bytes by concatenating without length markers.",
        "The cache read path prefixes tenant IDs. The matching invalidation path deletes bare keys, leaving the stored entry intact.",
        "A cache miss was reported without the key, write history or expiration time.",
    ),
    (
        "The renderer skips every node with no children before drawing it. Leaf nodes still carry visible text.",
        "TextNode inherits Node.render, which emits only children. The framework requires text leaves to implement render for their own content.",
        "The complete string reaches escape_html. Tested separately, escape_html double-encodes ampersands introduced by its earlier replacements.",
        "Preview escapes text before interpolation while print inserts raw text. Both templates require escaped content.",
        "The screenshot shows a blank heading. Neither source text nor generated markup is available.",
    ),
    (
        "Upload admission rejects files exactly at the inclusive byte limit. The stream is never opened.",
        "UploadStream.readinto returns a bytes object. The buffered I/O protocol expects the count written into the supplied buffer.",
        "All chunks arrive in order. Invoking join_chunks with two chunks reproduces the loss because it returns inside the loop.",
        "The resumable uploader counts the header toward payload size. The single-request uploader excludes it as both modes specify.",
        "The transfer stopped near the size limit. No response status or byte count was recorded.",
    ),
    (
        "The command dispatches only for a truthy verbosity level. Level 0 should run silently, but execution stops before launch.",
        "QuietCommand inherits Command.emit, which always prints progress. The command framework assigns suppression to the quiet subclass's emit hook.",
        "The parser passes the correct flags. Calling build_args on its own repeats the last option once per flag.",
        "Interactive mode honors an explicit verbosity of 0. Batch mode replaces it with the default under the same option contract.",
        "The process produced no output. Its exit status, flags and stderr were discarded.",
    ),
    (
        "The transaction wrapper commits whenever the result is truthy. A successful update returning zero rows never reaches commit.",
        "Transaction.__exit__ returns True on rollback, so with suppresses exceptions that this context manager must propagate.",
        "The caller passes both updates. Running apply_changes directly shows the second write reuses the first record's identifier.",
        "Single and bulk edits must roll back on validation failure. Single edit validates before commit, bulk edit commits before validation.",
        "A record changed after an error. There is no transaction ID linking the change to the failed request.",
    ),
    (
        "The matrix dispatcher requires equal shapes before calling the multiplier. Only the inner dimensions must match.",
        "Matrix.__matmul__ implements elementwise products, conflicting with the matrix product required for the @ operator on this type.",
        "The dimensions and rows reach dot_product correctly. Direct tests show its accumulator starts at one instead of zero.",
        "Dense input is interpreted row first, sparse input swaps row and column indices despite the same coordinate convention.",
        "Only the shape of the output is known. The input dimensions and selected operation were not logged.",
    ),
    (
        "The event loop discards a subscription when its queue is empty before awaiting new messages. Only closed subscriptions should be removed.",
        "Feed.__anext__ raises StopIteration at exhaustion. Async iteration expects StopAsyncIteration.",
        "The consumer passes the complete batch. Running unpack_events separately loses the last event through a [:-1] slice.",
        "Live delivery includes the event at the requested sequence. Replay starts one later despite the same inclusive start rule.",
        "A subscriber saw a sequence gap. Neither the producer log nor the subscription start position is available.",
    ),
)

_DEV = (
    (
        "The thermostat rejects negative readings before conversion, although the supported range extends down to minus forty.",
        "Temperature.__float__ returns a formatted string. Python requires a float result from that conversion hook.",
        "The sensor passes Celsius unchanged. Calling to_fahrenheit(0) alone gives zero because the formula omits the offset.",
        "Both charts use Celsius. Daily converts the Fahrenheit feed while weekly plots its raw values.",
        "The graph shows 32 with no unit, sensor metadata or original sample.",
    ),
    (
        "The export handler refuses to start if there are no rows. An empty table still requires a header.",
        "Record implements __getitem__ but inherits a placeholder __iter__ that yields nothing. The record must iterate over its column names.",
        "The row arrives intact. Formatting it with quote_field alone leaves embedded quotes undoubled.",
        "Clipboard and download exports promise identical CSV. Clipboard quotes fields containing commas, download simply joins them.",
        "The spreadsheet displays an extra column. The original CSV and import settings are unavailable.",
    ),
)

_TEST = (
    (
        "The thumbnail endpoint returns early when only width is supplied. Either dimension alone is sufficient to request proportional scaling.",
        "Thumbnail inherits Image.copy, which constructs a full Image. This subtype must override copy to preserve thumbnail metadata.",
        "The requested bounds reach fit_size intact. Testing fit_size separately shows it chooses the larger scale ratio and exceeds the box.",
        "Gallery and detail views request the same crop. Gallery passes coordinates as x,y while detail reverses them.",
        "The saved preview appears stretched. Neither original dimensions nor requested bounds survived.",
    ),
    (
        "A retry is queued for every exception before the failure is classified. Only transient failures qualify for another attempt.",
        "RetryPolicy is passed as a callable to the runner but defines only decide. The runner invokes policy(error) through __call__.",
        "The runner supplies the right attempt index. Running backoff independently reproduces constant delays because it raises one to that index.",
        "Foreground requests count the initial try toward the configured total. Background requests grant that many additional tries under the same setting.",
        "Several identical requests appear in the log without correlation IDs or responses to distinguish retries from separate jobs.",
    ),
    (
        "The document loader declines to parse unless the first character is a brace. Valid JSON arrays never reach the decoder.",
        "SettingsEncoder.default passes unsupported objects back unchanged. The JSONEncoder hook must delegate unknown types to the base implementation or raise TypeError.",
        "The decoder returns the correct nested dict. Calling flatten on that dict by itself overwrites repeated leaf names because it discards parent keys.",
        "Paste and file import accept the same JSON schema. Paste preserves null entries while file import filters them out.",
        "The config appears empty after restart. The original document and any parse diagnostics were overwritten.",
    ),
    (
        "The planner excludes a station before searching when its outgoing edge list is empty. A terminal station remains a valid destination.",
        "Route.__contains__ tests edge IDs, but station in route is defined by membership in the visited stations.",
        "The planner passes the ordered stops unchanged. Running distance_sum alone misses the final segment because its range ends one pair early.",
        "Map and itinerary use the same route order. Map reverses the predecessor chain before display, itinerary prints it from destination to origin.",
        "The route seems longer than expected. The endpoints, travel mode and closures at search time are unknown.",
    ),
)


def examples(split):
    """Return fresh (label, evidence) pairs in scenario order."""
    scenarios = {"train": _TRAIN, "dev": _DEV, "test": _TEST}[split]
    return [
        (label, f"Evidence: {observation}")
        for scenario in scenarios
        for label, observation in zip(_LABELS, scenario)
    ]
