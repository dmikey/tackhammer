"""Optional local film index. Run this file explicitly to import Vega movies.json."""
from collections import defaultdict
from functools import lru_cache
import hashlib
import json
import re
from pathlib import Path

SOURCE = "https://github.com/vega/vega-datasets/blob/main/data/movies.json"
DIGEST = "e63c499759e3b07b49563e036f55290f87feb56def8703ec049ca305ab1523d3"


def index(rows):
    titles = defaultdict(list)
    for row in rows:
        title = row.get("Title")
        if isinstance(title, str):
            titles[title.strip().casefold()].append(row)
    result = {}
    for key, matches in titles.items():
        if len(matches) != 1:
            continue
        row = matches[0]
        director = row.get("Director")
        if isinstance(director, str) and re.fullmatch(r"[\w .’'-]{3,70}", director):
            result[key] = (row["Title"], director)
    return result


@lru_cache(maxsize=1)
def load(path, stamp):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != DIGEST:
        return {}
    return index(json.loads(data))


def director(path, subject):
    try:
        record = load(path, path.stat().st_mtime_ns).get(subject.casefold())
    except OSError:
        return
    if record:
        title, name = record
        return dict(route="Local reference", answer=f"{name} directed {title}.",
                    links=[dict(title="Vega Datasets · Movies", url=SOURCE)])


if __name__ == "__main__":
    import sys
    from offline_library import DEFAULT
    source = Path(sys.argv[1])
    records = load(source, source.stat().st_mtime_ns)
    if not records:
        raise SystemExit("Expected the verified Vega movies.json file")
    target = DEFAULT.with_name("vega-movies.json")
    with target.open("xb") as dest:
        data = source.read_bytes()
        if hashlib.sha256(data).hexdigest() != DIGEST:
            raise SystemExit("Input changed")
        dest.write(data)
    print(len(records), "film credits imported")
