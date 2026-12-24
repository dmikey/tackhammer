"""Small synthetic regression set. Run in the bundled worker with embedding assets."""
import time
from intent import relevant_history
from vectors import encoder

pairs=[
 ('Keep battery consumption low','Minimize power draw'),
 ('Restore accidentally erased photos','Recover deleted pictures'),
 ('How do I catch the train?','Rail travel and station timetables'),
 ('Which adapters speed up model inference?','Accelerating neural network prediction'),
 ('Annual housing lease renewal','Extend rental contract'),
 ('Track customers who cancel subscriptions','Measure subscriber churn'),
 ('What flowers thrive in full sun?','Growing plants in bright sunlight'),
 ('What is the price of a flight?','Cost of airline tickets'),
 ('How do I fix a failing unit test?','Debugging broken software tests'),
 ('Encrypt stored files','Protecting data at rest'),
 ('Reduce database query latency','Faster SQL lookups'),
 ('Waterproof hiking boots','Rain resistant walking shoes')]

controls=['pick a song','plant a tree','build a house','sort a list','what is Russia',
          'summarize an article','install a font','update stock quotes','CSS web design',
          'who are you','find my keys','heat wave in Seattle']


def evaluate():
    if not encoder():raise RuntimeError('Missing local embeddings')
    rows=[dict(user=u,assistant='') for u,q in pairs]+[dict(user='Thanks',assistant='Sure'),dict(user='OK',assistant='')]
    t=time.perf_counter()
    correct=0
    extras=0
    for item,(_,question) in zip(rows,pairs):
        hits=relevant_history(question,rows)[:-2]
        correct+=int(item in hits)
        extras+=sum(h!=item for h in hits)
    unrelated=sum(bool(relevant_history(s,rows)[:-2]) for s in controls)
    print(f'{correct}/{len(pairs)} relevant turns found, {extras} extra hits, {unrelated}/{len(controls)} unrelated prompts retrieved old turns, {(time.perf_counter()-t)*1000:.2f} ms')


if __name__=='__main__':
    evaluate()
    evaluate()
