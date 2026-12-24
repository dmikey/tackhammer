"""Run with the runtime Python. Synthetic recall timing only, no live requests."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
if len(sys.argv)!=2 or sys.argv[1] not in ("memory","vectors"):
    raise SystemExit("Select memory or vectors. Run separately for cold timings.")
if sys.argv[1]=="vectors":
    import time, numpy as np
    from intent import TurnVectors
    from vectors import encoder
    m=encoder()
    for n in (32,256,1024):
     v=TurnVectors()
     rows=[f'Public report {i}: orders for model KF{i} include shipping, delivery and service. Customer pickup is available next week.' for i in range(n)]
     lat=[]
     for j in range(21):
      start=time.perf_counter()
      x=v.encode(m,[f'Which offer covers shipping for KF{j}?']+rows)
      score=x[1:]@x[0]
      lat.append((time.perf_counter()-start)*1000)
     print(n,'cold ms, warm p50 p95',np.round([lat[0],*np.percentile(lat[1:],[50,95])],2))
if sys.argv[1]=="memory":
    import numpy as np,time
    from memory_router import recall
    req={'history':[{'user':f'Project {i} kitchen layout','assistant':f'We decided to use cabinet style {i}.'} for i in range(32)],'project_memory':[[dict(user=f'Park {j} {i} decision',assistant=f'Choose supplier {j} for road {i}') for i in range(12)] for j in range(8)]}
    samples=[]
    for i in range(41):
     s=time.perf_counter()
     recall(f'What was the decision for Park {i%8} {i%12}?',req)
     samples.append(1000*(time.perf_counter()-s))
    print(samples[0],np.percentile(samples[1:],[50,95]))
