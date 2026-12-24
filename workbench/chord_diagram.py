"""Bounded, offline SVG renderer. Input consists only of chord symbols."""
import re

INTERVALS = {'':(0,4,7),'m':(0,3,7),'7':(0,4,7,10),'maj7':(0,4,7,11),
             'm7':(0,3,7,10),'dim':(0,3,6),'m7b5':(0,3,6,10)}
NATURAL = dict(zip('CDEFGAB',(0,2,4,5,7,9,11)))

def chord(symbol):
    if not isinstance(symbol,str) or len(symbol)>10:
        raise ValueError('Expected a short chord symbol')
    m=re.fullmatch(r'([A-G])([#b]?)(.*)',symbol.replace('♭','b').replace('♯','#'))
    if not m or m[3] not in INTERVALS:
        raise ValueError('Unsupported chord symbol')
    root=NATURAL[m[1]]+{'':0,'#':1,'b':-1}[m[2]]
    notes={}
    for i,distance in enumerate(INTERVALS[m[3]]):
        letter='CDEFGAB'[('CDEFGAB'.index(m[1])+2*i)%7]
        delta=(root+distance-NATURAL[letter]+6)%12-6
        notes[root%12+distance]=letter+('♭' if delta<0 else '♯')*abs(delta)
    return notes

def render(symbols):
    if not isinstance(symbols,(list,tuple)) or not 1<=len(symbols)<=8:
        raise ValueError('Use one to eight chords per page')
    height=106+176*len(symbols)
    out=[f'<svg xmlns="http://www.w3.org/2000/svg" width="800" height="{height}" viewBox="0 0 800 {height}" font-family="Helvetica,Arial,sans-serif" role="img">',
         '<title>Piano chords in root position</title>',
         f'<rect width="800" height="{height}" fill="#101b30" rx="20"/>',
         '<text x="32" y="43" font-size="25" font-weight="700" fill="#fff">Piano chords</text>',
         '<text x="32" y="69" font-size="15" fill="#bfd0ec">Root position · leftmost key is C</text>',
         '<circle cx="589" cy="44" r="7" fill="#f7ae45"/><circle cx="680" cy="44" r="7" fill="#408bf5"/>',
         '<text x="603" y="49" fill="#fff" font-size="15">Root</text><text x="694" y="49" fill="#fff" font-size="15">Tones</text>']
    for row,symbol in enumerate(symbols):
        notes=chord(symbol)
        label=symbol[0]+symbol[1:].replace('b','♭').replace('#','♯')
        out.extend([f'<g transform="translate(24 {92+176*row})">',
            '<rect width="752" height="162" rx="14" fill="#1d2d48"/>',
            f'<text x="18" y="63" font-size="30" fill="#fff" font-weight="700">{label}</text>',
            f'<text x="18" y="100" font-size="18" fill="#ceddf4">{"  ·  ".join(notes.values())}</text>'])
        whites=0
        overlay=[]
        for key in range(24):
            white=key%12 in NATURAL.values()
            x=204+whites*38-(0 if white else 12)
            w,h=(36,130) if white else (22,77)
            fill=('#f7ae45' if key==min(notes) else '#408bf5') if key in notes else ('#f7f8fa' if white else '#0d1423')
            rect=f'<rect x="{x}" y="16" width="{w}" height="{h}" rx="4" fill="{fill}" stroke="#1d2d48"/>'
            layer=out if white else overlay
            layer.append(rect)
            if key in notes:
                layer.append(f'<text x="{x+w//2}" y="{h+3}" text-anchor="middle" font-size="13" font-weight="700" fill="#081226">{notes[key]}</text>')
            whites+=int(white)
        out.extend(overlay)
        out.append('</g>')
    return '\n'.join(out+['</svg>'])

if __name__=='__main__':
    import sys
    print(render(sys.argv[1:]))
