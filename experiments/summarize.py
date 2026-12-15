import csv, statistics
with open('experiments/data/timings.csv') as f:
    rows = list(csv.DictReader(f))
times = {}
for width in (1,2,4):
    values = [float(r['gpu_ms_per_projection']) for r in rows if int(r['positions'])==width]
    assert len(values)==15 and min(values)>0
    times[width] = statistics.median(values)
    ratio = times[width]/times[1]
    print(f"{width} positions: median {times[width]:.3f} ms, {ratio:.2f}x cost, {width/ratio:.2f}x throughput if all useful")
