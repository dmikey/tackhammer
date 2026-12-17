"""Original Python fault-localization exercises. No external data or I/O.

The label identifies the first place worth inspecting given the observations:
definition (local computation or API contract), caller (integration or argument
binding), state (mutation or lifetime), failure (error and recovery paths).
"""

# Every focus appears in every training domain. Keep subsystem names neutral.
_DOMAINS = (
    ("billing", "invoice", "line items", "currency", "PDF export"),
    ("search", "query", "hits", "language", "autocomplete"),
    ("shipping", "manifest", "parcels", "warehouse", "label printing"),
    ("ledger", "journal", "entries", "account", "month-end close"),
    ("gallery", "album", "photos", "owner", "slideshow mode"),
    ("catalog", "collection", "products", "region", "storefront preview"),
    ("scheduler", "calendar", "events", "timezone", "agenda view"),
    ("support", "ticket", "messages", "queue", "email digest"),
    ("monitoring", "dashboard", "panels", "cluster", "incident view"),
    ("publishing", "edition", "articles", "locale", "print preview"),
    ("routing", "itinerary", "stops", "vehicle", "driver sync"),
    ("analytics", "report", "rows", "tenant", "CSV download"),
)

# m = package, n = object, r = members, k = partition key, w = workflow
_TRAIN = {
    "definition": (
        "In a clean interpreter {m}.core.page_{r_id}(xs, offset=2, limit=2) gives [] for five distinct {r}. The documented slice is xs[2:4]. No database involved.",
        "{w} shows duplicate {r}. Reduced to {m}/ordering.py where compare(a, b) and compare(b, a) both return -1 for equal ranks, violating the comparator contract.",
        "Every frontend miscounts active {r}. Calling count_active in {m}.stats with just one disabled record yields 1. The input flag is a real False, not a string.",
        "The public {n} constructor in {m}/models.py now rejects {k}= as an unexpected keyword. It is still required by the published protocol and the compatibility tests.",
        "Sorting a fresh {n} puts rank 10 before 2. Even without {w}, {m}.sort.rank_key(10) yields '10' despite the integer return contract.",
        "A one-record {n} loses its {k} in transit. In isolation {m}.codec.encode(obj) already lacks that required field although vars(obj) contains it.",
        "The traceback ends in {w}, but the bad value originates in {m}.maths.progress(1, 4). The utility promises a fraction and gives 0 even in the doctest.",
        "Filtering {r} by {k} includes partial matches. The standalone predicate in {m}/filters.py accepts 'west-2' for 'west' despite exact-match semantics.",
        "Our {n} validator rejects the maximum legal number of {r}. With MAX=8, {m}.validation.valid_size(8) is False and valid_size(7) is True. The upper bound is inclusive.",
        "Streaming {r} through {m}.batch.chunked(range(7), 3) produces lengths 3,3 instead of 3,3,1. This also happens when consuming the generator directly with list().",
    ),
    "caller": (
        "Only {w} drops the first ten {r}. A spy on {m}.core.page_{r_id} records offset=10 on page one. The adapter in views.py has a one-based page number and the core expects a zero-based offset.",
        "The {n} looks empty after CLI import. {m}.reader.load accepts a file object at position zero, but commands.py passes it the same stream it just consumed to count {r}.",
        "Since the SDK changed to keyword-only {k}, {w} raises TypeError. Other integrations work. The trace shows {m}/bridge.py still supplies the second argument positionally.",
        "Previewing a {n} works in the shell. During {w}, a mock of {m}.render sees the default {k} even though the request contains an override. The view never forwards that field.",
        "An async warning appears under {w}. {m}.client.fetch_{r_id} returns the right data when awaited. The endpoint passes a coroutine straight to json.dumps.",
        "The worker in {m}/jobs.py queues a {n} twice. The service spy sees two invocations from that single job, one for logging the result and one for returning it. Retries are disabled.",
        "After switching {m}.api to milliseconds, only {w} times out. Captured request options show timeout_ms=5 for the configured five seconds. The client works with 5000.",
        "A {n} with zero {r} fails only through {m}/http.py. The service supports an empty list but receives None from the route even when the JSON body contains [].",
        "When starting {w}, {m}.store.find is given the display name in place of the {k} ID. Both values are correct in the form and looking up the ID manually works.",
        "The traceback mentions missing {k} in {m}.models. Our patched constructor records an options dict nested under 'kwargs' instead of expanded keywords, exclusively from the {n} factory in importer.py.",
    ),
    "state": (
        "The second {n} created in a process starts with the first one's {r}. Both objects expose the same list identity in {m}.models even when constructed with no arguments.",
        "Changing {k} does not refresh {w} until {m}.lookup.cache_clear() runs. Both requests pass the right key. A cold lookup always returns the right {r}.",
        "A {n} loses its original ordering after {w}. The return value is fine but the list supplied to {m}.render has also been reordered. A shallow list copy prevents the symptom.",
        "Tests for {m}/config.py pass separately. Running test_override_{k} first changes the default {k} for every later {n} in that interpreter, even after the context exits normally.",
        "Concurrent {w} requests swap {k} values at an await point. Sequential runs work. Both tasks write to the same current_{k} attribute on the shared {m} service.",
        "After {m}.store.delete succeeds, the removed {n} still appears in {w}. The database row is gone. Rebuilding the in-memory index alone fixes it.",
        "Copying a {n} in {m}/models.py leaves distinct top-level objects but editing nested metadata on the copy changes the source. The two metadata dictionaries have identical ids.",
        "Repeatedly enabling and disabling {w} produces one extra notification per cycle. {m}.events has an ever-growing subscriber list even though all old views have closed.",
        "Memory keeps growing as {r} are processed. Weak references to completed {n} objects stay live until the module-level history in {m}/tracking.py is cleared.",
        "On reuse, {m}.builder emits {r} from every earlier {n} along with the new batch. The inputs are disjoint. Creating a fresh builder per batch avoids the accumulation.",
    ),
    "failure": (
        "{w} reports success with zero {r} when the backend is unreachable. Injecting ConnectionError into {m}.store shows the repository returning [] instead of propagating the outage.",
        "A malformed {n} should raise InvalidRecord with its original cause. {m}.reader catches ValueError, then masks it with KeyError while formatting an error message about {k}.",
        "An intermittent timeout in {m}.client stops {w} immediately despite three configured attempts. A simulated TimeoutError escapes on attempt one while ConnectionError gets all three tries.",
        "Cancelling {w} hangs shutdown. With {m}.worker blocked in await, task.cancel() reaches the broad exception handler and the loop restarts instead of letting cancellation propagate.",
        "During {n} import the third write raises OSError. The transaction wrapper in {m}/storage.py commits the first two {r} anyway. The contract requires rollback on any write exception.",
        "The real traceback disappears when {m}.export closes a broken stream. Both write and close raise, and only the cleanup error reaches {w}. The original write exception should win.",
        "A missing {n} should produce HTTP 404. {m}.store raises the expected NotFound, but the exception middleware responds with 500. Successful requests are unaffected.",
        "For a corrupt {n}, {m}.cli prints the expected diagnostic but exits with status zero. The parser raises the documented ParseError and the command catches it.",
        "A 403 from the {m} service causes {w} to keep retrying until the budget expires. The retry policy permits only transient 5xx responses. Reproduced with a stub returning a single permanent denial.",
        "When {m}.reader raises PermissionError, the fallback loads an unrelated default {n}. Only FileNotFoundError should trigger fallback. Both exceptions currently reach the same except branch.",
    ),
}

_DEV_DOMAINS = (
    ("music", "playlist", "tracks", "artist", "radio mode"),
    ("hospitality", "booking", "guests", "hotel", "online check-in"),
    ("education", "course", "lessons", "instructor", "student preview"),
    ("inventory", "shipment", "crates", "supplier", "dock intake"),
)

_DEV = {
    "definition": (
        "Why does {m}.normalize.slug('a  b') contain two hyphens? The slug grammar collapses all whitespace runs. A single example in the REPL is enough to reproduce.",
        "We traced incorrect {n} totals to {m}.pricing.round_fee. Given Decimal('2.5') this pure function returns 2 although its docstring guarantees half-up rounding to 3.",
        "Adding {r} exposed a collision in {m}.keys.make_key. The pairs ('ab','c') and ('a','bc') produce the same serialized key. The reversible format promises distinct encodings.",
        "The base class requires a read-only {k} property. {m}.models exposes a bound method for obj.{k} on a new {n}, breaking every compliant consumer.",
    ),
    "caller": (
        "Tracing {w} shows the form value 'false' becomes True before entering {m}.service. The handler uses bool() on raw text. The service correctly honors an actual False.",
        "The {m} plugin works by itself. The bootstrap module registers it under '{k}' but the documented lookup name for this plugin is '{n}'.",
        "In {w}, {r} appear in reverse. A breakpoint at {m}.sort shows reverse=True already set despite ascending order selected in the UI. Direct ascending sorts are fine.",
        "A {n} is linked to the wrong {k} during migration. The SQL is correct, yet the migration script supplies the IDs in the opposite order to the placeholders.",
    ),
    "state": (
        "Editing the {k} of a {n} leaves its computed title unchanged. Deleting the cached_property entry from __dict__ immediately exposes the new title.",
        "Opening two {m} sessions in separate tabs lets one tab's selected {r} leak into the other. Both session objects point to a single selection set declared on the class.",
        "The {n} editor works once after launch. On the next open the previous cursor position survives and skips half the {r}. Resetting the cursor restores normal behavior.",
        "Running {w} modifies nested values inside DEFAULT_OPTIONS in {m}/settings.py. All later requests inherit the changes even though each starts with DEFAULT_OPTIONS.copy().",
    ),
    "failure": (
        "A corrupt {n} aborts the whole batch of imports. The decoder flags the right record but the loop catches the exception outside the iteration and never visits subsequent records.",
        "If {w} fails midway, its temporary directory stays behind. The success path removes it. Simulating a disk error in {m}.writer reliably exposes the missing cleanup.",
        "When the {k} API returns 429 the {m} backoff helper immediately retries despite a valid Retry-After header. Normal responses never enter that branch.",
        "A {n} with malformed UTF-8 surfaces as 'unknown {k}'. The top-level exception mapper translates UnicodeDecodeError into a lookup diagnostic rather than reporting an encoding problem.",
    ),
}

# Individually authored holdout reports. No training or development substitutions.
_TEST = {
    "definition": (
        "The geometry module treats a point on the left edge as outside an inclusive rectangle. contains((0, 3), (0, 0, 5, 5)) alone returns False.",
        "A lexer test fails for a quoted comma. tokenize.py emits three tokens for 'x,\"y,z\"' even without the parser in the picture.",
        "I bisected the bad thumbnail dimensions to fit_box. For a 400 by 200 image in a 100 square it proposes 100 by 100, violating aspect preservation.",
        "Negative durations print with two minus signs. format_delta(-90) itself yields '--01:30' before the template layer sees it.",
        "An empty tree has depth zero by spec. Our recursive depth(None) evaluates to one, shifting the height of every tree.",
        "The new adapter cannot be instantiated because its abstract readinto method remains unimplemented. The class in io_adapter.py spells it read_into.",
        "Our diff viewer blames the wrong line. A unit probe of line_number at byte offset zero returns zero despite its one-based contract.",
        "The version checker says 2.9 outranks 2.11. Calling newer('2.9', '2.11') independently confirms the wrong boolean.",
        "Fractions representing 1/2 and 2/4 compare equal but have unequal hash values immediately upon creation. Neither object has been modified.",
        "The path matcher accepts a slash for a single '?' wildcard. A test against just the generated pattern in globber.py confirms that separator exclusion is missing.",
        "The matrix utility transposes a 2x3 grid into a 2x2 grid. Passing nested tuples directly to transpose reproduces the missing column.",
        "slug validation promises ASCII only. is_valid('π') succeeds even in a minimal test using no form framework.",
        "An interval spanning midnight is one day too short. In dates.py, days_between(Monday, Tuesday) gives one despite the inclusive endpoint convention requiring two.",
        "Bit 0 is always absent from unpack_flags(1). The public examples explicitly map 1 to READ and no other layer touches the integer.",
        "The archive builder isn't involved after all. checksum(b'') disagrees with the documented empty-input vector in a fresh unit test.",
        "Every renderer gets a string where the protocol specifies bytes. On a blank document, Document.to_bytes() itself yields ''.",
    ),
    "caller": (
        "pytest passes on the library yet the console command can't find its file. The argument namespace has source_path, while main.py reads the unrelated output_path and hands that to open.",
        "The HTTP endpoint gives a blank chart. Drawing the same points manually works. The controller pairs x with x instead of y before dispatching to the plotter.",
        "The same decimal is rounded correctly everywhere except checkout. Tracing the checkout plugin reveals it converts to float before invoking the Decimal-only formatter.",
        "Thumbnail creation runs synchronously. At the pool boundary the first argument to submit is already a finished image because dispatch.py evaluates resize immediately.",
        "The PDF says UTC even in Tokyo. The preference reaches the template tag, which drops tz when invoking the shared date filter. Supplying tz fixes the output.",
        "Why is our mock mailer unused? The application factory passes the supplied mailer to metrics and creates a live mailer for notifications despite dependency injection.",
        "The legacy command still sends bytes into a text-only parser. The other two entry points decode first, and the same fixture parses after decoding.",
        "The worker claims a missing database table. Its startup script selects the test configuration even with production selected, as confirmed just before connect().",
        "Appending via the toolbar truncates the note. A recording file object shows that toolbar.py asks for mode 'w' while the keyboard shortcut correctly requests 'a'.",
        "Bulk tagging affects just the final photo. The route receives all IDs but calls the bulk API with ids[-1:] in a single request.",
        "A service update made scale a named option. Only the notebook wrapper still puts the scale value into the positional color slot. The engine obeys both options correctly.",
        "Our podcast player jumps 60 times too far. Playback accepts seconds and the scrubber already emits seconds, but ui/events.py multiplies by 60 in between.",
        "The wizard prints a generator repr instead of names. Its final page interpolates the iterable directly, while joining the yielded strings gives the correct preview.",
        "A renamed field breaks one webhook. Its payload contains customer_id but hooks.py still looks up customer before passing the value to dispatch.",
        "Creating a note through REST inserts it under the root folder. The folder ID is present in the URL and absent from the create_note arguments captured by a fake repository.",
        "Export from the menu uses the system printer. The dialog selection is accurate and print_job accepts printer=, but the menu callback invokes it with only the filename.",
    ),
    "state": (
        "Changing one dataclass instance's tags changes its sibling's tags too. The default factory returns a module-global set on every invocation.",
        "After logout the next person sees the last user's initials until restarting the process. The session cookie is new but the singleton greeting object retains its first username.",
        "A config reload updates the raw port and leaves the derived URL pointing at the old port. Clearing the memoized URL fixes every subsequent connection.",
        "Duplicating a diagram shares its edges with the original. Removing a node from the duplicate also deletes edges from the source, which should be independent.",
        "RSS climbs with every completed task. The task registry still owns every finished Future after garbage collection and draining it releases the memory.",
        "The test that sets a temporary language passes. The following unrelated test still sees that language in thread-local storage after the override block completes.",
        "A warmed process keeps returning the old file after an atomic replacement at the same path. Clearing the path-keyed read cache exposes the replacement.",
        "Two parallel downloads intermittently interleave bytes. They have independent sockets but both streams reference the same reusable bytearray across awaits.",
        "A second pass over our reusable sequence is empty. The object holds an exhausted iterator in self._iter and hands back that identical object each time.",
        "Every time a document is reopened, one keystroke causes another extra save. Closed editor instances remain registered with the signal bus.",
        "Labels added during rendering are visible on the input graph afterward. The renderer promises to preserve the graph but writes into its node dictionaries.",
        "A second build includes warnings that belong to the previous build. Only the diagnostics collector persists between builds, and emptying it eliminates the duplicates.",
        "The cache serves identical translations for French and German once either has been requested. The stored key contains the phrase alone and a cold start reverses which language wins.",
        "After moving an item to a different group, both groups still list it. The primary mapping was updated but the reverse membership set kept the old association.",
        "A fresh workbook is correct. Undoing an edit mutates a prior snapshot as well because the history stores live cell references.",
        "Each new command inherits the last command's verbose flag. The parser object is reused and its defaults are overwritten during each successful run.",
    ),
    "failure": (
        "On invalid JSON the CLI prints a stack trace from the diagnostic formatter. Its attempt to read exc.filename hides the original JSONDecodeError.",
        "Our importer advertises best-effort processing. A single rejected row causes the exception handler to return from the whole function instead of moving on.",
        "Stopping a streaming response leaves an open file descriptor. GeneratorExit bypasses the close call placed after the final yield.",
        "The web layer translates a database timeout into 'user does not exist'. The repository emits the correct timeout, but the shared handler treats all database errors as missing rows.",
        "A bad certificate makes the client retry indefinitely. The retry classifier treats permanent validation errors as transient network failures.",
        "A failed rename still yields a success toast. The file manager catches OSError and unconditionally returns True from finally.",
        "If acquiring the second lock times out, the first lock is never released. Normal execution releases both, and a forced timeout strands the next job.",
        "An empty response should raise ProtocolError. Instead the recovery code tries to print the first byte of the empty buffer and raises IndexError.",
        "SIGINT no longer interrupts our interactive prompt. The prompt loop catches BaseException, displays 'invalid input', and starts over.",
        "When the last migration step fails, the application records the migration as completed anyway. The completion marker is written unconditionally during unwinding.",
        "The network client attempts the right number of retries but raises a generic RuntimeError with no cause on exhaustion. We need the last socket exception preserved.",
        "The optional plugin loader silently disables an installed plugin when one of its internal imports fails. Only absence of the plugin itself should be ignored.",
        "A denied file read leads to an empty settings file being written. The recovery handler interprets every I/O exception as a first launch.",
        "A corrupt archive leaves partial output behind. The extraction routine catches BadZipFile and exits before removing already extracted files.",
        "The validation library raises the right custom exception for a malformed postcode. The API's generic handler runs before the dedicated handler, turning a client error into HTTP 500.",
        "A worker dies after its queue briefly empties. The polling loop handles built-in TimeoutError but the queue signals the expected idle condition with queue.Empty.",
    ),
}


def examples(split):
    """Return a fresh list of (focus, report) pairs, interleaved by focus."""
    if split == "test":
        return [(label, reports[i]) for i in range(16) for label, reports in _TEST.items()]
    domains, patterns = {"train": (_DOMAINS, _TRAIN), "dev": (_DEV_DOMAINS, _DEV)}[split]
    return [
        (label, report.format(m=m, n=n, r=r, r_id=r.replace(" ", "_"), k=k, w=w))
        for m, n, r, k, w in domains
        for row in zip(*patterns.values())
        for label, report in zip(patterns, row)
    ]


# Closely matched initial symptoms deliberately support multiple diagnoses.
# Only the follow-up observations should distinguish the four labels.
_HARD_DOMAINS = (
    ("survey", "response", "questions", "team", "review screen"),
    ("payroll", "timesheet", "shifts", "department", "weekly summary"),
    ("training", "workout", "exercises", "coach", "mobile preview"),
    ("library", "shelf", "books", "branch", "public listing"),
    ("planning", "milestone", "tasks", "project", "timeline view"),
    ("kitchen", "recipe", "ingredients", "author", "shopping list"),
)

_HARD_TRAIN = (
    (
        "Reporter: {w} shows the previous {k} after changing a {n}. We saw a timeout yesterday. Maintainer: Can you disable caching and capture the raw {m} request?",
        {
            "definition": "QA: It persists. The request has both IDs in the right slots. The documented choose(old, new) helper returns old for two different nonempty strings, even in a new process. New should take precedence.",
            "caller": "QA: Still broken. choose(old, new) prefers new as specified. At the boundary with views.py the recorded positional pair is (current_id, previous_id), already inverted.",
            "state": "QA: Correct as soon as caching is off. Both captures show the new ID. With caching on, the stored response survives edits because the revision is absent from its key.",
            "failure": "QA: Still happens whenever the write times out. The request looks right. Simulating that exception makes save() return a success result and skip the user warning even though nothing was persisted.",
        },
    ),
    (
        "User: I get IndexError in {m}/display.py opening the last page of {r}. Reinstalling helped once. Dev: What does the pager emit before display? Page size is four.",
        {
            "definition": "Update: It advertises three pages for eight entries. The isolated page_count(8, 4) returns 3 and its contract disallows empty trailing pages. Same on a cold run.",
            "caller": "Update: The pager returns two pages correctly. The screen sends page index 2 for the second page despite the zero-based interface. Sending 1 fixes the same data.",
            "state": "Update: Initially two pages, both correct. After deleting the second page of entries the pager still holds two page objects until we invalidate its snapshot. Fetching directly returns four entries.",
            "failure": "Update: The last page request gets a 503. A broad except in the loader replaces that with an empty page despite the documented requirement to surface backend errors. Replaying a 200 works.",
        },
    ),
    (
        "Ticket: Since enabling {w}, logs say 'invalid {k}' on {n} import. Someone suggested flushing Redis. Reviewer: Try the tiny fixture offline with a known valid ID.",
        {
            "definition": "Result: No Redis involved. The validator accepts letters followed by digits per spec, yet valid_id('AB12') returns False. Its pattern stops after a single letter. All import paths agree.",
            "caller": "Result: valid_id('AB12') succeeds. The fixture has that exact value, yet a probe at validation sees the literal column heading. The CSV bridge iterates the mapping keys instead of values.",
            "state": "Result: Good until a different fixture is read. The module keeps a reference to the previous fixture's allowed IDs and skips rebuilding them when the file changes. A fresh interpreter works.",
            "failure": "Result: Valid by itself. Fault injection pinpoints a read timeout in the directory lookup. The broad exception translator rewrites that outage as invalid input, which the UI cannot distinguish from a genuine rejection.",
        },
    ),
    (
        "Ops: Missing {r} in the exported {n}. There's a deprecation warning in {m}/writer.py and a flaky disk on CI. Reply: Can we narrow this down with BytesIO?",
        {
            "definition": "Repro: Yes. The documented write_all accepts any iterable but its counting pass consumes a fresh one-shot iterator before encoding. Passing a list hides it. No reuse or stream errors.",
            "caller": "Repro: Yes through the admin action only. The writer requires a sequence, and receives an empty tuple. A breakpoint in the action shows it selects archived entries despite the active-only checkbox.",
            "state": "Repro: Only when sharing the exporter across runs. Its already_written set still contains the IDs from yesterday. Every item reaches the exporter and a fresh instance includes them all.",
            "failure": "Repro: No with ordinary BytesIO. A fake stream raising OSError reproduces it. The writer logs a warning then skips the chunk and reports a complete export, violating the all-or-error guarantee.",
        },
    ),
    (
        "Support: Saving a {n} twice sometimes raises DuplicateKey. The {w} was recently rewritten. Reviewer: The public save operation is idempotent. What does the storage trace say?",
        {
            "definition": "Follow-up: The minimal SQL builder for save generates plain INSERT for a valid conflict key even in its standalone test. Its documented output requires ON CONFLICT DO UPDATE. No UI is needed.",
            "caller": "Follow-up: The first click reaches save. The second follows a shortcut in the view that invokes create_only instead. Replaying both payloads via save works as documented.",
            "state": "Follow-up: Both calls reach save and the database has one correct row. The exception comes from an in-memory uniqueness index retaining provisional keys after successful writes. Clearing that index alone fixes it.",
            "failure": "Follow-up: Only during a concurrent insert. Storage signals a conflict exactly as expected. The recovery branch should retry as an update, but catches the wrong exception subclass and lets DuplicateKey escape.",
        },
    ),
)

_HARD_TEST = {
    "definition": (
        "Bug: charts look an hour stale. Comment: DST again? Edit: no timezone or persisted data involved. The duration utility promises elapsed hours, yet hours(timedelta(days=1, hours=1)) gives 1 even from the REPL.",
        "CI has a KeyError after a schema upgrade. I was asked to check old fixtures. A brand new schema generated with the required alias still omits that alias. The schema generator's own contract test fails before any consumer runs.",
        "We thought a retry had duplicated the final packet. Packet capture says one send. Feeding a single exact-width buffer to frame() emits a second empty frame although empty frames are forbidden by its docstring.",
        "Initial theory was a stale search index. Follow-up from QA: bypassing search still yields a bad match. The public literal matcher treats '.' as any character in a two-string unit test despite literal mode.",
        "A ZeroDivisionError comes from the dashboard after deploy. Does the widget need to guard empty inputs? Checked the shared ratio API. It explicitly guarantees None for denominator zero and ratio(5, 0) itself raises.",
        "Lint says unsupported keyword 'encoding'. Should we patch the wrappers? The new concrete reader narrowed its base protocol. All callers use the required encoding keyword and even the inherited conformance example now fails.",
        "Report says the retry counter never resets. Correction: captured values are always right. The stateless label formatter shows 1 for format_attempt(0) even though its specification calls for the exact decimal count.",
        "Restarting apparently cured the bad coordinates once. New evidence: on fresh inputs the rotation primitive sends (1,0) to (0,-1) at positive 90 degrees. Its public convention is counterclockwise in Cartesian space.",
    ),
    "caller": (
        "A TypeError points into csv.writer. We considered adding a conversion there. The new sync command opens its stream in binary mode despite the writer's text requirement. The identical records succeed via a text handle.",
        "Issue says the status widget keeps yesterday's number. Cache disabled, still broken. Logs reveal widget.py passes yesterday as both ends of the range. The query helper faithfully returns that interval.",
        "Should parse_date tolerate integers? The published endpoint accepts ISO strings and parse_date accepts them too. A request trace shows the new form adapter replacing the date with its numeric weekday before dispatch.",
        "A stack trace starts in render_card with a missing title. Reviewer wondered about defaulting it. The mandatory title is present in the database and the serializer drops it from its explicit field list only on the compact route.",
        "Double notifications after reconnect looked like lingering subscribers. We counted one subscriber and no retries. The reconnect hook sends once itself and also asks publish to notify, which it does correctly.",
        "Why would the app hit a timeout when the server responds in 20 ms? The helper honors seconds. Follow-up: the desktop bridge divides the configured 2 seconds by 1000 even though preferences are already stored in seconds.",
        "An apparent cache leak shows one customer's address on another order. Every request starts a new process. A spy at fetch_address sees order.pk where the route should supply order.customer_id. The lookup matches its argument.",
        "Review suggested changing the default ordering after a regression. Confirmed that stable_sort still honors its key. The report command now passes str.lower rather than the required numeric extractor for strings of digits.",
    ),
    "state": (
        "An intermittent ValueError says 'closed file' during image reads. Is the filename wrong? All paths exist. The second request reuses the handle cached by the first even though its context manager has since closed it.",
        "Route tests return 404 only in the full suite. Debug update: URL and parameters match passing runs. A fixture replaces the global route table and its teardown restores a reference to the same mutated dictionary.",
        "We blamed a missing await for the profile mix-up. The requests actually await every call with correct IDs. Both coroutines use the same service field to hold the active profile between suspension and rendering.",
        "What looked like a flaky network retry duplicates lines on successful imports too. A parser retains its partial-line buffer after EOF. A second file starts with the tail of the first even on an in-memory stream.",
        "Should validation ignore unknown options? Fresh jobs accept the fixture. A preceding run removes recognized keys from the class-level options map, leaving the next validator with an empty whitelist.",
        "Permission denied after switching workspaces. The request carries the correct workspace and the policy source grants access. Tracing shows the process reuses a prior decision stored by username alone until manual eviction.",
        "A decimal conversion regression appeared after a rounding test. Running the same function in isolation works. That test changes the thread's decimal context in place and never restores its original precision.",
        "A report says sorting the preview breaks the next save with an integrity error. The sort order itself is right. Preview and persistent model share a mutable list, so previewing silently changes the saved sequence.",
    ),
    "failure": (
        "The dashboard displays stale data. Clearing every cache makes no difference. An upstream 502 is correctly detected, then a rescue block serves yesterday's snapshot without the required degraded-service warning.",
        "A missing translation sends us to the login page. Is the locale wrong? The locale is valid. The exception router treats all LookupError instances like missing sessions instead of letting missing strings use fallback text.",
        "Work items appear stuck in progress after Ctrl-C. Inspected the database and it records starts correctly. The cancellation branch bypasses the required release step and leaves the job leased for an hour.",
        "We suspected the parser rejected tabs. It correctly rejects a malformed header. During recovery the handler reads an unset line number, replacing the useful syntax diagnostic with UnboundLocalError.",
        "A sync status stays green after a rejected upload. Both the response and the service exception contain the rejection. The orchestration layer returns success from its cleanup clause even while unwinding.",
        "Rebuilding the index didn't help our missing records. The third item hits a temporary read error. The retry loop advances to item four instead of repeating item three, silently losing that record.",
        "The renderer appears to hang on an empty document. Follow-up: empty documents render instantly. When a font is absent, the fallback recursively retries the same missing font without a stopping condition.",
        "Is the worker passing a bad filename? No, the file is genuinely missing. The worker should send the job to the dead-letter queue, but the exception path acknowledges it before recording the rejection and never forwards it.",
    ),
}


def hard_examples(split):
    """Return matched diagnostic conversations or separately written test cases."""
    if split == "test":
        return [(label, reports[i]) for i in range(8) for label, reports in _HARD_TEST.items()]
    if split != "train":
        raise KeyError(split)
    return [
        (label, (opening + " " + evidence).format(m=m, n=n, r=r, k=k, w=w))
        for m, n, r, k, w in _HARD_DOMAINS
        for opening, branches in _HARD_TRAIN
        for label, evidence in branches.items()
    ]
