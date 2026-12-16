"""Small M1 calibration. No model or global kernel is changed."""
import json
import statistics
import time
import mlx.core as mx
from inference.metal_attention import attend


def measure(options, reference):
    mx.eval(reference)
    times = {name: [] for name in options}
    errors = {}
    for name, fn in options.items():
        errors[name] = float(mx.max(mx.abs(fn().astype(mx.float32)-reference)).item())
    names = list(options)
    for trial in range(11):
        for name in names[trial % len(names):]+names[:trial % len(names)]:
            start = time.perf_counter_ns()
            mx.eval([options[name]() for _ in range(8)])
            times[name].append((time.perf_counter_ns()-start)/8000)
    return {name: dict(median_us=round(statistics.median(samples[2:]),2),
                       max_error=errors[name]) for name,samples in times.items()}


def calibration(n, heads):
    q = mx.random.normal((1,heads,1,128)).astype(mx.float16)
    kv = mx.random.normal((1,16,n,128)).astype(mx.float16)
    def attention(pair):
        return mx.fast.scaled_dot_product_attention(q,*mx.split(pair,2,axis=1),scale=128**-.5)
    packed = {b:mx.quantize(kv,group_size=64,bits=b) for b in (4,8)}
    mx.eval(kv, q, *packed.values())
    sizes = {str(b):sum(x.nbytes for x in data) for b,data in packed.items()}
    sizes['16'] = kv.nbytes
    def unpack(b):
        return mx.dequantize(*packed[b],group_size=64,bits=b)
    reference = attention(unpack(8))
    opts = {f'8/split{s}':lambda s=s: attend(q,packed[8],n,s) for s in (8,16,32,64)}
    opts.update({'16/mlx':lambda:attention(kv),'8/mlx':lambda:attention(unpack(8)),
                 '4/mlx':lambda:attention(unpack(4))})
    data = measure(opts,attention(kv))
    for k in opts:
        b = k.split('/')[0]
        data[k]['bytes'] = sizes[b]
        if 'split' in k:
            data[k]['kernel_error'] = mx.max(mx.abs(opts[k]()-reference)).item()
    return data


def select(rows, budget, error):
    feasible = [k for k,v in rows.items() if v['bytes']<=budget
                and v['max_error']<=error and v.get('kernel_error',0)<.002]
    return min(feasible,key=lambda k:rows[k]['median_us'],default=None)


if __name__ == '__main__':
    mx.random.seed(716)
    mx.set_cache_limit(16*1024**2)
    report = {}
    for heads in (16,32):
        for n in (127,511,2047):
            rows = calibration(n,heads)
            report[f'{heads}x{n}'] = dict(rows=rows,
                normal=select(rows,rows['16/mlx']['bytes'],.02),
                compact=select(rows,rows['8/mlx']['bytes'],.02))
    print(json.dumps(report,indent=2,allow_nan=False))
