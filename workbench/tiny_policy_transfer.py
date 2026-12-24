"""Frozen contextual transfer checks. No fitting on this file."""
import tiny_policy as p
import numpy as np
cases = [
 ('Draft a short bio for an archivist.', [
 ('110','Replace the last adjective.'), ('110','Use a warmer voice.'), ('101','Why did you choose that opening?'), ('100','Is that too long?'), ('000','Who invented microfilm?')]),
 ('Compare a bicycle and a scooter.',[
 ('101','How do those differ in a city?'),('100','Which is lighter?'),('001','Why do spokes need tension?'),('001','How do wheels balance each other?'),('000','Name two bicycle brands.')]),
 ('Explain rainfall patterns.',[
 ('100','And near the equator?'),('101','Explain your conclusion in detail.'),('001','How does fog develop?'),('000','How many inches equal a foot?'),('100','Is the same true in April?')]),
 ('Draft an invitation for a bike ride.',[
 ('110','Change the meeting point to city hall.'),('110','Drop the exclamation marks.'),('000','Write a poem about gears.'),('101','Why did you pick that tone?'),('001','How do bike brakes work?')]),
 ('Name three bridges in London.',[
 ('100','When did the oldest open?'),('101','How do the three compare?'),('000','What is a cantilever?'),('001','Explain the physics of suspension bridges.'),('100','Which one was built last?')]),
 ('Draft two descriptions of our new desk.',[
 ('110','Combine them into one.'),('110','Delete the reference to oak.'),('101','How are the two different?'),('001','What causes wood to warp?'),('000','Is walnut a hardwood?')]),
 ('Compare a trie to a hash table.',[
 ('100','Can it store emojis?'),('101','Why did you prefer the latter?'),('001','How do hash collisions happen?'),('000','List two sorting algorithms.'),('001','Explain binary search to a student.')]),
 ('Write an intro to a history podcast.',[
 ('110','Put the date at the beginning.'),('110','Cut the first paragraph.'),('100','What year did you mention?'),('101','Explain your choice of words.'),('000','Name a museum in Nairobi.')])]
if __name__=='__main__':
    rows=[(old,q,y) for old,items in cases for y,q in items]
    old,q,y=zip(*rows)
    s=p.predict(p.features(q,old),p.weights())
    t=np.array([list(v) for v in y],int)
    ok=(s>.5)==t
    print('correct',ok.sum(0),'joint',ok.all(1).sum(),'of',len(rows))
    for r,v,a in zip(rows,s,ok):
        if not all(a): print(r,v.round(2))
