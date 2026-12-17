"""Synthetic Python repair decisions. Each issue and patch has five possible outcomes.

Keep entire scenario families and their domain vocabulary together in one split.
Within a family only the observations distinguish the five next actions.
"""

from random import Random

_LABELS = ("siblings", "protocol", "callee", "guard", "abstain")
_DOMAINS = {
    "train": "Parcel Beacon Invoice Sample Ticket Ribbon",
    "dev": "Lantern Vessel Mosaic Anchor",
    "test": "Turbine Stencil Capsule Compass",
}

# Each tuple contains issue, attempted change, then observations in _LABELS order.
# {C} is the class name and {n} the corresponding module or variable.
_CASES = {
    "train": (
        (
            "Export {n} objects as plain dictionaries.",
            "Changed export(x) to return x.to_dict().",
            "Live{C} now works. The patch added to_dict = as_map to Live{C} only. Cached{C} and Remote{C} still declare as_map alone.",
            "AttributeError: '{C}' object has no attribute 'to_dict'. The class stores fields in self.data. The exporter requires to_dict() on each object.",
            "Even {C}.to_dict(x) returns a string. Its body is return encode(self.data). encode calls json.dumps instead of copying the mapping.",
            "All populated records pass. For {C}(None), dict(self.data) raises TypeError. Missing data should export as an empty dict.",
            "CI says 'export failed'. No exception, input, or failing assertion was saved.",
        ),
        (
            "Display {n} names without extra whitespace.",
            "Updated format_name(value) to call value.strip().",
            "The long label now passes. SHORT_LABEL and MENU_LABEL still use lambda x: x.name while LONG_LABEL uses lambda x: format_name(x.name).",
            "The value is a {C}Name instance. AttributeError on strip(). Other name objects expose strip() returning trimmed self.text. This one only defines lower().",
            "format_name is a facade around clean_text. Calling clean_text(' a ') directly gives ' a'. Its final line still reads return s.rstrip().",
            "format_name(None) raises AttributeError. Every string passes. The documented result for a missing name is ''.",
            "One screenshot looks misaligned. We have no raw name or comparison between the old and new versions.",
        ),
        (
            "Make {n} queues usable in a for loop.",
            "Replaced the indexed loop with for item in queue.",
            "Memory{C}Queue gained __iter__ = values. The Disk and Network queue definitions have the identical values generator but still lack that alias.",
            "TypeError: '{C}Queue' object is not iterable. Its only accessors are push and pop. Consumers need an iterator over self.items without removing entries.",
            "Both iter(queue) and queue.walk() skip the first entry. __iter__ just returns self.walk(). walk yields from self.items[1:].",
            "Nonempty queues iterate correctly. On zero items __iter__ returns None, causing TypeError: iter() returned non-iterator. Expected zero iterations.",
            "The process stopped during a large import. There is no traceback and we cannot tell whether it reached the loop.",
        ),
        (
            "Accept a new 'quiet' mode in the {n} tool.",
            "Added 'quiet' to the command's mode choices.",
            "The CLI passes. The config and environment schemas both still list choices=('fast', 'safe'). They mirror the command choices for every older mode.",
            "Parsing succeeds. getattr(driver, mode)() raises AttributeError because {C}Driver implements fast() and safe() but no quiet().",
            "The command delegates to resolve_mode. resolve_mode('quiet') alone raises ValueError at the hardcoded allowlist in modes.py.",
            "String modes pass. For mode=None the new mode.lower() crashes before the default 'safe' can be used.",
            "A user says quiet mode still seems loud. No command line, configuration or example output accompanies the report.",
        ),
        (
            "Compare two {n} snapshots by content.",
            "Changed same(a, b) to return a == b.",
            "The patch enabled @dataclass(eq=True) on Local{C}. The corresponding Archived{C} and Shared{C} records still have eq=False and compare by identity.",
            "Two {C} instances with identical fields compare unequal. {C} inherits object.__eq__ unchanged. The contract requires comparing self.fields.",
            "same just invokes equality. {C}.__eq__ calls key(self) == key(other). Direct key(x) includes id(x), making copies differ.",
            "Comparisons between snapshots pass. Comparing a snapshot with an int raises AttributeError on other.fields instead of returning NotImplemented from __eq__.",
            "The nightly summary reports two mismatches without showing the operands or the comparison used.",
        ),
        (
            "Read compressed {n} streams in chunks.",
            "Switched consume(source) to source.read(4096).",
            "Only the gzip adapter was updated to read(size=-1). The bz2 and xz adapters still declare read(self), so both reject the extra argument.",
            "AttributeError: '{C}Stream' object has no attribute 'read'. It exposes a buffer but lacks the read(size) interface the consumer uses.",
            "consume passes 4096 correctly. Direct stream.read(4096) also drains the file. Inside read, self.buffer.read() discards the size argument.",
            "Positive sizes pass. read(0) returns the entire stream because size or -1 treats zero like an omitted size. Zero should return b''.",
            "The job timed out again. There are no samples of the stack, timing breakdowns, or reproducing streams.",
        ),
        (
            "Keep {n} cache keys stable after a restart.",
            "Changed cache_key(x) to use x.digest().",
            "The patch pinned algorithm='sha256' in the file cache declaration. The memory and database cache declarations still specify algorithm='random' and fail the same restart check.",
            "The cache expects a digest() method. {C} only has a payload attribute and inherits no digest implementation. Calling cache_key raises AttributeError.",
            "The new cache_key forwards unchanged. Calling {C}.digest() in two processes gives different values. Its implementation returns hash(self.payload).",
            "Byte payloads pass. Only str payloads raise TypeError inside hashlib.sha256. The format specifies UTF-8 for text.",
            "An operator saw a cache miss once. We have neither the two keys nor confirmation that the entry was persisted.",
        ),
        (
            "Close {n} resources on exiting a with block.",
            "Wrapped use(handle) in with handle as h.",
            "The patch registered close callbacks for local handles only. Both REMOTE_HANDLERS and TEMP_HANDLERS still pair open with None in their cleanup slots.",
            "TypeError: '{C}Handle' object does not support the context manager protocol. It defines close but neither __enter__ nor __exit__.",
            "__exit__ calls release(self.fd). A direct release(fd) leaves the descriptor open too. release just logs the descriptor and returns.",
            "Normal cleanup passes. A failed open leaves fd=None and close(None) raises TypeError. No cleanup is needed when there is no descriptor.",
            "A machine ran out of descriptors overnight. No allocation trace ties the leak to this path.",
        ),
    ),
    "dev": (
        (
            "Sort {n} rows by increasing rank.",
            "Reworked ordered(rows) to use sorted(rows).",
            "The primary view sets order='asc' now. The compact and print views still declare order='desc' in the same view table and both reverse the result.",
            "sorted raises TypeError: '<' not supported between instances of '{C}Row'. Rows have rank but the class supplies no __lt__. The public API promises comparable rows.",
            "ordered delegates to sorted. Row comparisons go through rank_key. Direct rank_key(row) returns -row.rank and inverts every pair.",
            "Integer ranks work. A missing rank causes None < 2 to raise TypeError. Unranked rows belong at the end.",
            "The latest build shows a different order. The original rows and expected ranks were not recorded.",
        ),
        (
            "Allow {n} paths in the file loader.",
            "Passed the path directly to open(path).",
            "Adding {C}Path to the input registry fixed load_text. The matching load_binary and load_lines registrations still accept only str and bytes.",
            "open rejects {C}Path. os.fspath(path) raises TypeError. The class stores self.raw but provides no __fspath__ for path consumers.",
            "The loader forwards path to open. Calling path.__fspath__() itself drops the directory because it returns basename(self.raw).",
            "Valid paths load correctly. An empty string reaches open('') and raises FileNotFoundError instead of selecting the default file.",
            "Tests failed on one runner. Its filesystem and the exception message are unavailable.",
        ),
    ),
    "test": (
        (
            "Report the number of active {n} entries.",
            "Made the status line show len(collection).",
            "The patch set active_only=True on the status counter. The badge and tooltip counters in the same table still set active_only=False and include retired entries.",
            "TypeError: object of type '{C}Collection' has no len(). This container exposes self.active but never defines __len__, required by size consumers.",
            "The status line prints len(collection) accurately. __len__ returns count_active(self.rows). A direct count_active call counts retired rows because it returns len(rows).",
            "The only failure occurs before initialization. collection is None and len(None) crashes. The status line should display zero until initialization finishes.",
            "A support ticket says the total seems wrong. No entries, expected count, or actual count are attached.",
        ),
        (
            "Permit submitting a {n} job with await.",
            "Updated the caller to use await job.",
            "The patch switched the batch route to Async{C}Job. The interactive and scheduled route declarations still construct Sync{C}Job and fail on await.",
            "TypeError: object {C}Job can't be used in 'await' expression. Its run() coroutine works but the job class lacks __await__ for direct awaiting.",
            "The await expression reaches execute(job). Awaiting execute(job) independently returns a coroutine instead of the result. Its final statement is return worker(job) where worker is async.",
            "Real jobs pass. With an empty work list, next_job() returns None and await None raises TypeError. An idle cycle should simply skip submission.",
            "The worker stopped responding once after the change. Logs end at startup and provide no task or exception details.",
        ),
    ),
}


def examples(split: str) -> list[tuple[str, str]]:
    """Return balanced, reproducibly shuffled (next action, report) pairs."""
    if split not in _CASES:
        raise ValueError("split must be train, dev or test")
    rows = []
    for issue, attempt, *observations in _CASES[split]:
        if len(observations) != len(_LABELS):
            raise ValueError(f"Incomplete observation set for {issue}")
        for name in _DOMAINS[split].split():
            for label, evidence in zip(_LABELS, observations):
                report = f"Issue: {issue}\nAttempt: {attempt}\nEvidence: {evidence}"
                rows.append((label, report.format(C=name, n=name.lower())))
    Random(731).shuffle(rows)
    return rows


# Short source contrasts. A title is a reporter's hypothesis, often inaccurate.
# Keep all five diagnoses plausible until the final line.
_SHORT_NAMES = {
    "train": "Reel Prism Crate Meadow",
    "dev": "Kite Timber Fable Clover",
    "test": "Harbor",
}

_SHORT = {
    "train": (
        (
            "Check {n} input types", "Added isinstance(x, str) in save.",
            "Text{C}.suffix = '.txt' fixed save. Plain{C} and Raw{C} have the same suffix field still set to None.",
            "{C}.save calls self.write(x); class {C} has self.file.write but no write. save needs a writable receiver.",
            "save -> pack(x); pack('ok') alone fails at x.decode(). The str check in save is correct.",
            "save accepts str and bytes. isinstance(x, str) rejects b'ok' before pack can handle it.",
            "isinstance(x, str) matches the stated input contract. No rejected value shown.",
        ),
        (
            "Missing {n} iterator", "Edited scan(items).",
            "scan checks if self.closed: raise Closed. Adjacent read and peek still access the same closed buffer unchecked.",
            "iter({C}()) fails. {C} wraps self.rows, a list. No __iter__ on the wrapper.",
            "scan returns parse(items). parse([1, 2]) alone drops 1 at items[1:].",
            "scan([]) hits items[0]. Spec says no matches for empty input.",
            "def scan(items): return iter(items). No example of a failing call.",
        ),
        (
            "Fix all {n} variants", "Changed the default delay.",
            "Red{C}.delay = 5 now passes. Blue{C}.delay = 0 and Gray{C}.delay = 0 violate the same minimum.",
            "Scheduler reads obj.delay. {C} has self.config.delay only; no delay property on {C}.",
            "UI passes delay=5 to schedule. schedule ignores it: return enqueue(delay=0).",
            "delay = value or 5 overwrites an explicit 0. Only None means default.",
            "DEFAULT_DELAY = 5. No requirement for other defaults or failing run.",
        ),
        (
            "Wrong helper in {n} renderer", "Replaced draw(x) with render(x).",
            "draw_line now requires if not ready: raise Busy. draw_arc and draw_dot still render before ready.",
            "render calls bytes(x); {C} stores self.payload as bytes but supplies no __bytes__. TypeError on conversion.",
            "render delegates to raster. raster(x) alone shows the same inversion at pixels[::-1].",
            "render accepts integer widths only. isinstance(w, int) lets True through as width 1.",
            "draw = render. No observed difference or exception after the edit.",
        ),
        (
            "Handle empty {n} values", "Modified normalize(v).",
            "Only {C}A.blank = '' changed. {C}B.blank and {C}C.blank remain None; both must serialize as ''.",
            "normalize calls v.lower(). {C}Text wraps self.text but lacks lower(); other text adapters forward it.",
            "normalize returns fold(v). fold('ABC') directly gives 'ABC' due to return s.upper().",
            "v.strip() fails only on None. Contract maps absent text to ''.",
            "if v is None: return '' already covers the reported case. No counterexample.",
        ),
        (
            "Add {n} comparison method", "Patched compare(a, b).",
            "lt now calls require_same_unit(a,b). le and gt still compare raw values across units.",
            "compare uses a < b. {C} defines __eq__ only; ordering should follow self.score.",
            "compare calls score(a). score(x) itself rounds 1.9 to 1 via int(x.value), losing precision.",
            "type(a) is {C} excludes valid {C} subclasses. Failure occurs before comparison.",
            "isinstance(a, {C}) accepts the subclass in question. No trace from compare.",
        ),
        (
            "Bad {n} type check", "Edited the public remove function.",
            "remove_one now checks self.locked. remove_last and remove_all mutate the same locked list without checking.",
            "remove invokes del store[k]. {C} has __getitem__ and self.data is a dict. Missing __delitem__ on store.",
            "remove delegates to erase(k). erase(k) alone deletes the first row at rows.pop(0), ignoring k.",
            "if not k: raise ValueError blocks valid key 0. Only None is forbidden.",
            "if not isinstance(k, int): raise TypeError agrees with docs. No failing key supplied.",
        ),
        (
            "Make {n} adapters consistent", "Updated send(request).",
            "Http{C}.timeout = 10 fixed hangs. Tcp{C}.timeout and Udp{C}.timeout still None despite the shared limit.",
            "send calls request.encode(). {C}Request holds self.body as str but lacks the required encode method.",
            "send passes headers to post. post(url, headers) calls request(url, headers={{}}), dropping them.",
            "Headers may be any Mapping. isinstance(h, dict) rejects a valid read-only mapping.",
            "send delegates to post as documented. No response, error, or request sample.",
        ),
    ),
    "dev": (
        (
            "Repair {n} buffer protocol", "Changed copy(src).",
            "copy now validates src.open. clone and duplicate still accept closed sources contrary to the same rule.",
            "copy calls src.read(). {C} exposes self.stream.read only. AttributeError on src.read.",
            "copy calls transfer(src). transfer itself truncates at src.read(1) even with long inputs.",
            "copy rejects bytearray via type(src) is bytes. Both binary forms are supported.",
            "copy(b'abc') passes. Report contains no other input.",
        ),
        (
            "Missing {n} bounds check", "Tweaked slice_rows.",
            "First{C}.limit = 20 now matches spec. Last{C}.limit and Random{C}.limit still hardcode 10.",
            "rows[:n] raises TypeError. {C}Rows has self.sequence but no __getitem__ to forward slices.",
            "slice_rows calls take(rows,n). take([1,2],2) yields [1] at rows[:n-1].",
            "n=None means unlimited. if n < 0 raises TypeError for that case.",
            "if n is not None and n < 0: raise ValueError. This matches spec; no failing slice.",
        ),
    ),
    "test": (
        (
            "Check {n} identifier type", "Changed lookup(key).",
            "lookup verifies self.connected now. fetch and query still use disconnected sessions, forbidden on all three paths.",
            "lookup uses key in index. {C}Index holds self.keys but lacks membership and iteration. TypeError on in.",
            "lookup passes key to seek. seek('Ab') fails directly because it lowercases case-sensitive keys.",
            "if isinstance(key, str): raise TypeError has polarity reversed; only strings are allowed.",
            "if not isinstance(key, str): raise TypeError correctly rejects nonstrings. Missing traceback.",
        ),
        (
            "Add missing {n} method", "Updated flush().",
            "Writer.flush now asserts not self.finalized. Writer.append and Writer.commit still run after finalization.",
            "sink.flush() fails on {C}Sink. Its self.output implements flush, but the sink itself exposes only write.",
            "flush invokes drain(q). drain(q) by itself leaves one entry because it loops while len(q) > 1.",
            "flush pops unconditionally. An idle queue raises IndexError instead of doing nothing.",
            "def flush(self): self.output.flush(). No evidence that the output lacks flush.",
        ),
        (
            "Align {n} field defaults", "Changed new_record().",
            "East{C}.zone = 'UTC' now. West{C}.zone and North{C}.zone still default to local despite a common UTC policy.",
            "Factory calls cls.from_row(row). {C} has an ordinary constructor only; no from_row classmethod.",
            "new_record calls build(zone='UTC'). build always returns Record(zone='local') even when invoked directly.",
            "zone.strip() crashes on omitted zone=None. Absent zone should select UTC.",
            "The diff changes zone='local' to zone='UTC'. No assertion or documented default.",
        ),
        (
            "Move {n} conversion to helper", "Edited as_number(v).",
            "as_int rejects nonfinite values via isfinite. as_float and as_decimal still accept infinity against the shared contract.",
            "float(v) fails for {C}Value. self.amount converts fine; wrapper defines neither __float__ nor __index__.",
            "as_number delegates to scale. scale(2) alone returns 2000 at v * 1000; factor should be 100.",
            "isinstance(v, float) rejects 3. Both int and float are valid.",
            "as_number(3.0) == 3.0. No failing value or evidence implicating scale.",
        ),
        (
            "Empty {n} batches fail", "Reworked submit(batch).",
            "Only Daily{C}.allow_empty is now True. Weekly{C} and Annual{C} still declare allow_empty=False under the same policy.",
            "submit calls reversed(batch). {C}Batch stores a deque but has no __reversed__ or sequence interface.",
            "submit calls split_batch. split_batch([1]) alone loses the tail at rows[:-1].",
            "sum(rows) / len(rows) divides by zero for []. Expected an empty result.",
            "if len(batch) == 0: return [] already passes the provided assertion.",
        ),
        (
            "Make {n} objects hashable", "Changed store(obj).",
            "store checks obj.valid before indexing. replace and insert still index invalid objects in the same table.",
            "hash(obj) raises unhashable type: '{C}Key'. Immutable key defines __eq__ by code but no __hash__.",
            "store forwards to bucket(obj). bucket('x') alone fails at hash([obj]); it wraps keys in a list.",
            "store accepts tuples too. type(obj) is str rejects ('a', 'b') before hashing.",
            "hash(obj) succeeds in isolation. No failure showing how store used it.",
        ),
        (
            "Check every {n} serializer", "Edited dump(value).",
            "Json{C}.indent = 2 fixed output. Yaml{C}.indent and Text{C}.indent still use 4; format requires two spaces everywhere.",
            "dump calls value.to_wire(). {C} has a codec that supports to_wire but no corresponding instance method.",
            "dump forwards to quote. quote('a') itself emits double delimiters at repr(repr(s)).",
            "if value is None: return '' is correct. The next value[0] raises IndexError for empty strings which must also return ''.",
            "Only dump('abc') output is shown. Expected wire format unspecified.",
        ),
        (
            "Fix {n} parser delegation", "Updated parse_line(s).",
            "parse_line now enforces max_size. parse_block and parse_token still accept oversized inputs despite the global cap.",
            "parse_line calls s.split(','). {C}Line contains self.raw text but lacks the split behavior required of line adapters.",
            "parse_line uses tokenize(s, ','). tokenize('a,b', ',') returns one token because it calls s.split(';').",
            "if not isinstance(s, bytes) rejects text. The API accepts str as well as bytes.",
            "Both tokenize and parse_line produce the documented result for the sole example.",
        ),
    ),
}


def concise_examples(split: str) -> list[tuple[str, str]]:
    """Short evidence-only contrasts, independent of the longer exercises."""
    if split not in _SHORT:
        raise ValueError("split must be train, dev or test")
    reports = []
    for issue, attempt, *evidence in _SHORT[split]:
        if len(evidence) != len(_LABELS):
            raise ValueError(f"Incomplete observation set for {issue}")
        for name in _SHORT_NAMES[split].split():
            for label, observation in zip(_LABELS, evidence):
                report = f"Issue: {issue}\nAttempt: {attempt}\nEvidence: {observation}"
                reports.append((label, report.format(C=name, n=name.lower())))
    Random(803).shuffle(reports)
    return reports
