"""New prompt set. Compare the guard against the original launcher and fixed settings."""
from experiments import bench_v2
bench_v2.CASES={
 'chat':'Explain why bread rises in a warm kitchen and what happens when it bakes.',
 'code':'Implement a Python function that removes duplicate strings while preserving the first occurrence. Include tests.',
 'data':'Generate CSV with 25 rows of fictional employees, including id, first name, department, and shift.',
 'edit':'Rewrite these records with west changed to east. Preserve all other text and formatting.\n'+'\n'.join(f'record {i} | zone west | team {i+21} | active yes' for i in range(12)),
 'copy':'Transcribe the following passage twice without adding a heading.\nOn Friday evening, the last train stopped beside a narrow river. A woman in a yellow coat stepped out, unfolded a faded map, and followed the path toward the village lights.',
 'story':'Write a funny story about a library that accidentally lends out a live owl.'
}
if __name__=='__main__': bench_v2.main()
