"""Fourth set. Keep separate from model selection."""
import tiny_policy as p
import numpy as np
cases=[
('Write a caption for the orchard.',[
('100','Which fruit did you name?'),('110','Make it punchier.'),('101','Why that adjective?'),('001','Why do pears bruise?'),('000','List three winter fruits.')]),
('Compare Kotlin with Swift.',[
('100','Which one uses ARC?'),('001','How does a compiler work?'),('101','Explain the tradeoffs you mentioned.'),('000','What is a byte?'),('100','What did you recommend?')]),
('Draft a meetup flyer.',[
('110','Drop the address.'),('110','Shorten the headline.'),('100','When did we say it starts?'),('000','Name a city in Quebec.'),('101','Why does that sound formal?')]),
('Give me an itinerary for a rail journey.',[
('100','How much did you say it costs?'),('110','Replace the final stop.'),('000','Is Prague in Europe?'),('001','What makes a train derail?'),('101','Why is the second leg longer?')]),
('Explain tidal currents.',[
('101','How would they affect a kayak?'),('100','And around Japan?'),('000','Who invented the sextant?'),('001','How do coral reefs form?'),('001','Why does the Moon look orange?')]),
('Write a paragraph on architecture.',[
('110','Rewrite this for children.'),('100','Which period did you cite?'),('001','Explain how a truss works.'),('000','Name a Danish architect.'),('101','Why did you select that building?')]),
('Compare three databases.',[
('100','Can the third do joins?'),('101','Why does that need an index?'),('000','Is JSON binary?'),('001','Explain how a cache works.'),('110','Turn this into a table.')]),
('Draft a memo on recycling.',[
('110','Remove the final line.'),('101','How did you choose those examples?'),('100','What figure did you give?'),('000','What is bronze?'),('001','How is paper made?')])]
if __name__=='__main__':
 rows=[(a,b,c) for a,items in cases for b,c in items]
 old,y,q=zip(*rows)
 s=p.predict(p.features(q,old),p.weights())
 ok=(s>.5)==np.array([list(v) for v in y],int)
 print('correct',ok.sum(0),'joint',ok.all(1).sum(),'of',len(rows))
 for r,v,a in zip(rows,s,ok):
    if not all(a):print(r,v.round(2))
