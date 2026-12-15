import argparse,json,statistics,time
from run import generate,load,mx
from inference.prompts import TEST
from inference.policy import predict
from inference.calibrate import precision

CASES={**TEST,'retrieve':'Read the entries below. Reply only with the four digit value for item 32.\n'+'\n'.join(f'item {i} has value {1000+i*71}' for i in range(52))}
def main():
    p=argparse.ArgumentParser()
    p.add_argument('file')
    p.add_argument('modes')
    p.add_argument('--fast',action='store_true')
    p.add_argument('--tokens',type=int,default=48)
    p.add_argument('--rounds',type=int,default=1)
    args=p.parse_args()
    modes=args.modes.split(',')
    model,tok=load('model-fast' if args.fast else 'model')
    with open(args.file,'w') as out:
        for mode in modes:
            generate(model,tok,'Repeat the word lime ten times. lime lime lime lime lime lime',mode,8,policy=predict)
        for r in range(args.rounds):
            for i,(name,prompt) in enumerate(CASES.items()):
                offset=(i+r)%len(modes)
                for mode in modes[offset:]+modes[:offset]:
                    mx.reset_peak_memory()
                    row=generate(model,tok,prompt,mode,args.tokens if name!='retrieve' else 24,policy=predict)
                    row.update(case=name,trial=r,text=tok.decode(row['ids']))
                    print(json.dumps(row),file=out,flush=True)
                    print(name,mode,row['fp'],row['bits'],round(row['tps'],1),round(row['ttft_ms']),round(row['peak']/1e6),round(row['kv']/1e6,1),row['text'][:15].strip(),flush=True)
if __name__=='__main__': main()
