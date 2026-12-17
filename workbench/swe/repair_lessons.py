"""Independent repair lessons with competing diagnoses for each failed edit."""

from random import Random

_LABELS = ("siblings", "protocol", "callee", "guard", "abstain")
_NAMES = {
    "train": "Ledger Notebook Almanac Gazette Handbook",
    "dev": "Atlas Journal Catalog Register",
    "test": "Archive Directory Manifest Inventory",
}

# Issue, attempted edit, then alternative observations in label order.
# Keep all variants of each scenario together to avoid split leakage.
_CASES = {
    "train": (
        (
            "After book.rename('West'), book.title must be 'West' on the same {C}.",
            "Changed the web handler to assign book = book.rename(title).",
            "Rename hooks for title, subtitle and caption share one spec. Only caption now calls setattr. The other two still use replace and lose the edit.",
            "The quoted call ignores the result. {C}.rename returns replace(self, title=s). An alias still sees 'East'. The public method promises mutation.",
            "rename already calls self.set_title(s). In {n}/storage.py set_title does title = s. Invoking it alone leaves self.title unchanged.",
            "Every name except '' takes effect. Clearing hits if s: self.title = s and leaves the old text. Empty text is allowed.",
            "A second tab shows 'East'. Neither instance identity nor the title immediately after rename was captured.",
        ),
        (
            "Use page in book to test membership by page number in {C}.",
            "Adjusted the search widget to use book.pages.keys().",
            "The membership table sets by_number=True for front pages. Body and appendix fields still have by_number=False and compare page objects.",
            "TypeError on 7 in book. {C} owns a pages dict keyed by number but supplies no containment or iteration methods. The widget bypasses the public operation.",
            "{C}.__contains__ calls has_page(self.pages, k). has_page compares k against pages.values(), so even has_page({{7: p}}, 7) is False.",
            "Every stored number works except 0. __contains__ starts with if not k: return False. Page zero is the cover.",
            "The lookup failed after pagination changed. It isn't clear which numbers were in the book at lookup time.",
        ),
        (
            "Support book[2] for zero-based {n} access.",
            "Added an index method to {n}/preview.py.",
            "The schema emits positional access for paragraphs now. Identical entries for figures and notes still declare positional=False and both fail indexing.",
            "The example imports {C} from {n}.core. That class has self.rows and get(i) but no __getitem__. Python reports object is not subscriptable.",
            "core.__getitem__ forwards i to locate(i). locate(2) itself picks row 1 via self.rows[i - 1] in {n}/layout.py.",
            "Index 2 works. Only negative indexes break the documented bounds rule because self.rows[-1] silently returns the last row.",
            "Preview tests are green. A report mentions IndexError but doesn't give the index, collection size or traceback.",
        ),
        (
            "Allow bytes(book) to produce the UTF-8 {n} payload.",
            "Changed download() to return book.text.encode().",
            "Schema fields intro, body and footer use the same codec option. Only intro switched to utf8. Body and footer still emit UTF-16 bytes.",
            "The download works. bytes(book) still raises TypeError on a plain {C}. The class has text and dump() but no __bytes__ or iterable fallback.",
            "__bytes__ returns pack(self.text). pack('A') gives two bytes because {n}/wire.py calls encode('utf-16-be').",
            "Every str encodes correctly. For text=None, self.text.encode() raises AttributeError. Absent payloads represent b''.",
            "A consumer rejected one download. Its transport logs omit the raw bytes and the expected encoding.",
        ),
        (
            "Make copy.copy(book) detach the editable {n} notes list.",
            "Copied the list in the editor's duplicate command.",
            "notes, tags and links are mutable list fields with the same ownership rule. Only tags gained copy=list. Notes and links retain copy=identity.",
            "copy.copy({C}()) still shares notes. The class relies on default shallow copying and has no __copy__ hook. The issue calls copy.copy outside the editor.",
            "__copy__ assigns clone.notes = duplicate(self.notes). The imported duplicate in {n}/util.py returns its argument unchanged, verified with is.",
            "Populated lists detach properly. Only notes=None fails in list(self.notes). Unloaded notes must stay None on the copy.",
            "Two windows show the same edit. There is no trace indicating whether either window requested a copy.",
        ),
        (
            "Make format(book, 'short') show the {n} abbreviation.",
            "Taught render(book, style) to recognize 'short'.",
            "The style registry sets short=abbr for the author field. Title and publisher still use short=full despite the same abbreviation requirement.",
            "{C} defines __str__ only. format(book, 'short') raises TypeError from object.__format__ before render runs.",
            "__format__ passes 'short' through to abbreviate(name, style). abbreviate('North Bay', 'short') yields 'North Bay' because it checks style == 'brief'.",
            "Nonempty names give the right initials. Only a blank name fails at words[0]. The format specifies '?' for unnamed books.",
            "A screenshot shows a long heading. It doesn't identify the style requested or which renderer drew it.",
        ),
        (
            "After book.add(row), the existing {C} must include row.",
            "Modified import_rows to collect the object returned by add.",
            "The field specs for add use append for events now but concatenate into discarded temporary lists for both rows and comments. Those two checks still fail.",
            "add is implemented as return type(self)(self.rows + [row]). The documented expression doesn't bind a result. Existing references see no insertion.",
            "add passes row to store.insert(row). Tracing insert shows self.rows + [row] with no assignment. Calling insert without book reproduces it.",
            "Adding rows works except for the first insertion. if self.rows: self.rows.append(row) skips a valid empty list.",
            "The import wrote fewer rows than expected. The input count was measured before filtering and there is no per-row trace.",
        ),
        (
            "Enable book |= changes to apply {n} corrections in place.",
            "Added a merge helper in the CLI.",
            "Merge policy is 'update' for prices after the edit, but still 'skip' for taxes and totals in adjacent schema entries. Only those fields stay stale.",
            "a = book followed by book |= changes leaves a unchanged. {C} only implements __or__, which builds a fresh object. The operator must preserve aliases.",
            "__ior__ calls apply_changes(self.data, changes) then returns self. apply_changes in {n}/merge.py does data = data | changes, rebinding its local.",
            "Mappings merge correctly except when an incoming value is 0. The comprehension filters with if value even though only None means unchanged.",
            "An old total appeared after sync. The incoming corrections and the state before sync are unavailable.",
        ),
    ),
    "dev": (
        (
            "The example book.clear() should empty the original {C}.",
            "In reset_view, rebound book to the return value of clear().",
            "Reset policies on the entries and indexes fields still say keep=True. Only the matching metadata field changed to keep=False and clears.",
            "The standalone example discards the return. clear simply returns {C}(). The public contract says to mutate the receiver like dict.clear().",
            "clear invokes backend.truncate(). A direct truncate() also leaves all rows intact. In {n}/db.py the SQL runs but the transaction always rolls back.",
            "Only a second clear crashes. self.entries.pop() raises IndexError before the reset on an already empty list. Repeated calls should be harmless.",
            "After reopening the app, rows are back. It may have reloaded a backup. The state just after clear wasn't checked.",
        ),
        (
            "Permit reversed(book) over {n} sections.",
            "Reversed a list inside print_sections().",
            "Traversal settings enable reverse for chapters now. Sections and footnotes still have forward_only=True in the same table and reject reversal.",
            "TypeError: '{C}' object is not reversible. It implements __iter__ over self.sections but neither __reversed__ nor the sequence fallback.",
            "__reversed__ calls walk(self.sections, backwards=True). walk([1,2], backwards=True) yields 1 then 2. Its loop always uses iter(items).",
            "With any sections the output is correct. With none, __reversed__ returns None instead of an empty iterator.",
            "Print and preview disagree on order. We don't know the original sequence or which view used reversed.",
        ),
    ),
    "test": (
        (
            "The documented book.sort() call must reorder this {C} by key.",
            "Made the report writer consume the list returned by sort().",
            "Rows sort now. Groups and categories have the same key field but retain sort_on_request=False beside the updated rows declaration.",
            "{C}.sort returns sorted(self.rows, key=by_key). The example never assigns that result. A reference to book.rows must observe the new order.",
            "sort passes self.rows to reorder in {n}/ops.py. reorder([3,1]) leaves its input untouched because it assigns rows = sorted(rows) locally.",
            "Every list of keyed rows sorts. A single missing key triggers None < 3. Rows without keys belong last.",
            "Two reports differ on a pair of entries. We lack their keys and the ordering rule for ties.",
        ),
        (
            "Expose named {n} columns through dir(book) for completion.",
            "Edited the console completer to read book.columns.",
            "In the column declarations, code gained discoverable=True. Name and region retain discoverable=False and are the only missing names.",
            "getattr(book, 'code') works via __getattr__. dir(book) uses object.__dir__ and misses all dynamic columns. {C} has no custom __dir__.",
            "__dir__ delegates to exported_names(self.columns). exported_names(['code']) produces [] because {n}/schema.py keeps only names starting with '_'.",
            "Normal columns appear. One unnamed column makes dir(book) sort None alongside str and raise TypeError. Unnamed columns should be omitted.",
            "The console suggests nothing in one session. There is no dir output or list of configured columns from that session.",
        ),
    ),
}


def examples(split: str) -> list[tuple[str, str]]:
    """Return a stable shuffle of balanced (action, report) pairs."""
    if split not in _CASES:
        raise ValueError("split must be train, dev or test")
    rows = []
    for issue, attempt, *observations in _CASES[split]:
        if len(observations) != len(_LABELS):
            raise ValueError(f"Incomplete case: {issue}")
        for name in _NAMES[split].split():
            for label, evidence in zip(_LABELS, observations):
                report = f"Issue: {issue}\nAttempt: {attempt}\nEvidence: {evidence}"
                rows.append((label, report.format(C=name, n=name.lower())))
    Random(431).shuffle(rows)
    return rows
