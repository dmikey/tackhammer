"""Read-only, bounded spreadsheet inspection. Never evaluate formulas or links."""
import csv
from decimal import Decimal, localcontext
import posixpath
import re
from xml.etree import ElementTree as ET
from zipfile import ZipFile
from workspace import safe_path

LIMIT=16*1024**2
MAX_ROWS=100000
MAX_COLUMNS=128


def xml(z,name):
    if z.getinfo(name).file_size>8*1024**2:
        raise ValueError('Sheet exceeds the 8 MiB XML limit.')
    data=z.read(name)
    if b'\x00' in data or b'<!' in data:
        raise ValueError('Unsupported worksheet markup.')
    return ET.fromstring(data)


def workbook(path,question):
    with ZipFile(path) as z:
        if len(z.infolist())>1000 or sum(x.file_size for x in z.infolist())>32*1024**2:
            raise ValueError('Workbook exceeds the 32 MiB unpacked limit.')
        links={x.get('Id'):x.get('Target') for x in xml(z,'xl/_rels/workbook.xml.rels')
               if x.get('TargetMode')!='External' and x.get('Type','').endswith('/worksheet')}
        sheets={}
        for sheet in xml(z,'xl/workbook.xml').findall('./{*}sheets/{*}sheet'):
            rid=next((v for k,v in sheet.attrib.items() if k.endswith('}id')),None)
            if rid in links and sheet.get('state','visible')=='visible':
                sheets[sheet.attrib['name']]=posixpath.normpath(posixpath.join('xl',links[rid])).lstrip('/')
        if not sheets: raise ValueError('No visible worksheets.')
        name=next((s for s in sorted(sheets,key=len,reverse=True)
                   if re.search(r'(?<!\w)'+re.escape(s)+r'(?!\w)',question,re.I)),None)
        if not name and len(sheets)>1:
            return 'Choose a sheet by name: '+', '.join(list(sheets)[:30]),()
        name=name or next(iter(sheets))
        if not sheets[name].startswith('xl/worksheets/'): raise ValueError('Invalid worksheet path.')
        strings=[]
        if 'xl/sharedStrings.xml' in z.namelist():
            strings=[''.join(t.text or '' for t in x.findall('.//{*}t')) for x in xml(z,'xl/sharedStrings.xml')]
        tree=xml(z,sheets[name])
    def rows():
        for row in tree.iterfind('./{*}sheetData/{*}row'):
            values=[]
            for cell in row.findall('{*}c'):
                reference=cell.get('r')
                letters=re.fullmatch(r'([A-Z]{1,3})[1-9]\d*',reference) if reference else None
                if reference and not letters: raise ValueError('Invalid cell reference.')
                pos=0
                for ch in letters[1] if letters else '':
                    pos=26*pos+ord(ch)-64
                if not letters: pos=len(values)+1
                if pos<=len(values): raise ValueError('Duplicate or out-of-order cells.')
                if pos>MAX_COLUMNS: raise ValueError('Use at most 128 columns.')
                values.extend(['']*(pos-1-len(values)))
                value=cell.findtext('{*}v','')
                kind=cell.get('t')
                if cell.find('{*}f') is not None: value='[formula]'
                elif kind=='s':
                    if not re.fullmatch(r'[0-9]{1,9}',value) or int(value)>=len(strings):
                        raise ValueError('Unknown shared string.')
                    value=strings[int(value)]
                elif kind=='inlineStr': value=''.join(t.text or '' for t in cell.findall('.//{*}t'))
                elif kind=='b': value='TRUE' if value=='1' else 'FALSE'
                values.append(value)
            yield values
    return 'Sheet '+name+' · raw cell values, formulas skipped',rows()


def summarize(rows,question,points=None):
    rows=(r for r in rows if any(c.strip() for c in r))
    header=next(rows,[])
    if not header: return 'No populated rows.'
    if len(header)>MAX_COLUMNS: raise ValueError('Use at most 128 columns.')
    stats=[[0,0,Decimal(0),None,None] for _ in header]
    sample=[]
    chart_rows=[]
    count=0
    with localcontext() as ctx:
        ctx.prec=96
        for count,row in enumerate(rows,1):
            if count>MAX_ROWS or len(row)>len(header):
                raise ValueError('Use up to 100,000 rows and a header for every column.')
            if points is not None and count<=20: chart_rows.append((count,row))
            if count<=3: sample.append(' | '.join(c[:48].replace('\n',' ') for c in row[:8]))
            for stat,raw in zip(stats,row):
                value=raw.strip()
                if not value: continue
                stat[0]+=1
                if not re.fullmatch(r'[+-]?(?:\d+\.?\d*|\.\d+)',value) or len(value)>40: continue
                n=Decimal(value)
                stat[1]+=1
                stat[2]+=n
                stat[3]=n if stat[3] is None else min(n,stat[3])
                stat[4]=n if stat[4] is None else max(n,stat[4])
        result=[f'{count:,} data rows · {len(header)} columns · first row treated as headers']
        order=sorted(range(len(header)),key=lambda j:header[j].casefold() not in question.casefold())
        if points is not None:
            numeric=[j for j in order if stats[j][1]]
            if numeric:
                j=next((k for k in numeric if header[k] and header[k].casefold() in question.casefold()),numeric[0])
                for number,row in chart_rows:
                    raw=row[j].strip() if j<len(row) else ''
                    if len(raw)>40 or not re.fullmatch(r'[+-]?(?:\d+\.?\d*|\.\d+)',raw):continue
                    label=f'#{number}' + (' '+row[0][:24] if j else '')
                    points.append(dict(label=label,value=float(raw)))
                if points:
                    result.append('Bar chart · '+header[j][:80]+' · numeric values from the first 20 data rows')
                    result.extend(f"{pt['label']} → {pt['value']:g}" for pt in points)
        for j in order[:16]:
            filled,num,total,lo,hi=stats[j]
            desc=f'{header[j][:80] or j+1} — {count-filled} blank'
            if num:
                desc+=f', {num} numeric, sum {total}, mean {total/num:.8g}, min {lo}, max {hi}'
            result.append(desc)
        if len(header)>16: result.append('Showing 16 columns. Ask by column name to prioritize others.')
        if sample: result+=['First rows',' | '.join(h[:48] for h in header[:8]),*sample]
    return '\n'.join(result)


def inspect(root,relative,question,points=None):
    if not root: raise ValueError('Choose a workspace first.')
    path=safe_path(root,relative)
    if path.stat().st_size>LIMIT: raise ValueError('Select a table smaller than 16 MiB.')
    ext=path.suffix.lower()
    if ext=='.xlsx':
        label,rows=workbook(path,question)
        return label+'\n'+summarize(rows,question,points) if rows else label
    if ext not in ('.csv','.tsv'): raise ValueError('Choose CSV, TSV or XLSX.')
    with path.open(encoding='utf-8-sig',newline='') as f:
        delimiter='\t' if ext=='.tsv' else ','
        if ext=='.csv':
            sample=f.read(65536)
            f.seek(0)
            # A spreadsheet export can include a delimiter directive.
            first=sample.splitlines()[0] if sample else ''
            if first.lower() in ('sep=;', 'sep=,', 'sep=\t'):
                delimiter=first[-1]
                next(f)
            elif ';' in first:
                try:
                    delimiter=csv.Sniffer().sniff(sample,delimiters=',;').delimiter
                except csv.Error:
                    pass
        return summarize(csv.reader(f,delimiter=delimiter,strict=True),question,points)
