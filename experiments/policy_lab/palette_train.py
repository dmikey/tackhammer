"""Use measured image features, never pretend this updates the diffusion model."""
import csv,json,random,sys
from pathlib import Path
from dialogue import messages
from voice_art import ORIGINAL

def examples(folder):
    docs=json.loads((folder/'sources.json').read_text())
    with (folder/'timings.csv').open() as f:
        features={r['image']:r for r in csv.DictReader(f) if r['size']=='64'}
    for doc in docs:
        r=features[Path(doc['file']).stem]
        red,green,blue,contrast=(int(r[k]) for k in ('red','green','blue','contrast'))
        color=f'#{red:02X}{green:02X}{blue:02X}'
        note=f'Measured mean sRGB {color}, luma standard deviation {contrast}/255.'
        light=(54*red+183*green+19*blue)//256
        tone='dark' if light<90 else 'bright' if light>166 else 'mid-tone'
        advice=('Leave room for one small, bright focal point.' if light<90 else
                'Anchor the composition with a darker silhouette.' if light>166 else
                'Try separating foreground and background by value.')
        split='valid' if 'Astronaut' in doc['title'] else 'train'
        yield split,('What is the average color?\n'+note,f'{color} is the measured mean, not necessarily the most common color.')
        yield split,('How would you light a new scene with this palette?\n'+note,f'Start with a {tone} field near {color}. {advice}')

def prepare(root):
    data=list(examples(root.parent/'art'))
    folder=root/'palette'
    folder.mkdir(exist_ok=False)
    for split in ('train','valid'):
        pairs=[r for s,r in data if s==split]
        if split=='train': pairs.extend(ORIGINAL[-8:])
        random.Random(90).shuffle(pairs)
        (folder/(split+'.jsonl')).write_text(''.join(json.dumps(dict(messages=messages(r)))+'\n' for r in pairs))
    cfg=json.loads((root/'medium/run.yaml').read_text())
    cfg.update(data=str(folder),adapter_path=str(folder/'adapter'),iters=46,steps_per_eval=46,save_every=46)
    (folder/'run.yaml').write_text(json.dumps(cfg))
if __name__=='__main__':prepare(Path(sys.argv[1]))
