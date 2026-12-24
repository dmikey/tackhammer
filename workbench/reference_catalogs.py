"""Small optional offline catalogs. Only accept the reviewed source snapshots."""
import csv
import hashlib
import io
import json
from functools import lru_cache
from pathlib import Path

COUNTRIES = ('countries.json','26b1a54a95537bac320e9f8555f5f58e881e223b140c4efd3ca81802dcfd57ac',
             'https://github.com/mledoze/countries/blob/master/countries.json')
CREDITS = ('top.csv','3f791b0e289e34e70ba5c66fd0c0ad8c0c00acbc75218df1feab6a83eb6f3ab3',
           'https://github.com/premrpinto/IMDB-Movies-dataset/blob/main/imdb_top_1000.csv')


def verified(path, digest):
    if path.stat().st_size > 3000000:
        return
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() == digest:
        return data


@lru_cache(maxsize=2)
def read(path, spec, stamp):
    data = verified(path, spec[1])
    if not data:
        return {}
    if spec == COUNTRIES:
        return {row['name']['common'].casefold(): row for row in json.loads(data)}
    from film_reference import index
    return index(dict(Title=row['Series_Title'], Director=row['Director'])
                 for row in csv.DictReader(io.StringIO(data.decode('utf-8-sig'))))


def lookup(folder, relation, subject):
    if relation not in ('directed','capital','currency','continent','region','subregion','official language'):
        return
    spec = CREDITS if relation == 'directed' else COUNTRIES
    path = folder / spec[0]
    try:
        row = read(path, spec, path.stat().st_mtime_ns).get(subject.casefold())
    except OSError:
        return
    if not row:
        return
    if spec == CREDITS:
        title, name = row
        answer = f"{name} directed {title}."
        label = "Film credits · premrpinto movie dataset"
    else:
        name = row['name']['common']
        label = "Countries · mledoze"
        if relation == 'currency':
            values = [f"{item['name']} ({code})" for code,item in row.get('currencies',{}).items()]
        elif relation == 'capital':
            values = row.get('capital',[])
        elif relation == 'official language':
            values = list(row.get('languages',{}).values())
        elif relation=='continent':
            region=row.get('region')
            subregion=row.get('subregion')
            if region=='Americas':
                region='South America' if subregion=='South America' else 'North America' if subregion in ('North America','Central America','Caribbean') else None
            values=[region]
        else:
            values = [row.get(relation)]
        if len(values)!=1 or not values[0]:
            return
        answer = f"{name}’s {relation} is {values[0]}."
    return dict(route='Local reference',answer=answer,links=[dict(title=label,url=spec[2])])


if __name__ == '__main__':
    # Import explicitly. Normal conversation never downloads a catalog.
    from offline_library import DEFAULT
    import sys
    folder = DEFAULT.parent/'catalogs'
    folder.mkdir(exist_ok=True)
    for spec in (COUNTRIES,CREDITS):
        source = Path(sys.argv[1])/spec[0]
        data = verified(source,spec[1])
        if not data:
            raise SystemExit(f"Unexpected file contents for {source}")
        dest = folder/spec[0]
        if not dest.exists():
            with dest.open('xb') as f:
                f.write(data)
        print(spec[0],len(read(dest,spec,dest.stat().st_mtime_ns)))
