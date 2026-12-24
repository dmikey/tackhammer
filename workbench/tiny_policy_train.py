"""Reproducible local multi-label training. Hold out phrasing families and entities."""
import argparse
from pathlib import Path
import numpy as np
import tiny_policy as p

TRAIN = [
('000','What is {a}?|Tell me about {a}|Name a use for {b}|Describe {a} briefly|Where is {b} used?|Give me a fact about {b}|What is the cost of {b}?|Define {a}|What do people call {a}?|When did {b} emerge?|Who invented {a}?|Write a note about {a}|Make a short post on {b}|Draft a paragraph on {a}|What is new in {b}?|Change topics to {b}'),
('001','Explain how {a} works|Why is {b} useful?|Compare {a} with {b}|How does {a} work?|Why do people need {b}?|Walk me through {a}|Teach me about {a}|Explain the difference between {a} and {b}|What makes {b} different from {a}?|Why does {a} matter?|How do we use {b}?|Explain {a} with an example'),
('100','And {b}?|What about {b}?|Same for {b}|Which one is cheaper?|What about the second option?|And the first one?|What came next?|When was that?|Who made it?|Where did it start?|Is it common?|Can it replace {b}?|How much does that cost?|What was the other one called?|Does that include {b}?|Which would you choose for {b}?|I meant {b}|Go on|What about it in relation to {b}?'),
('101','Why is that?|How does that work?|Compare it to {b}|Why would I pick that over {b}?|How is it different from {b}?|Explain the latter|Why does that happen?|What makes it useful for {b}?|How would that help with {b}?|Can you explain that example?|Why not {b} instead?'),
('110','Make it shorter|Rewrite that for a beginner|Add a sentence about {b}|Use {b} instead|Drop the bit about {a}|Keep it under ten words|Revise it to include {b}|Remove the introduction|Make that friendlier|Try again with {b}|Change the title to mention {b}|Cut the last line|Replace {a} with {b}|Turn this into a letter|Keep the meaning but simplify it|Make the second one more direct|Put that into bullets|Try a warmer tone')]
TRAIN += [
('000','Is {a} a science?|Can a student learn {b} at home?|Does {b} require a license?|Give me a short note about {b}|Write three lines on {a}|Create a workshop for {b}|Make a checklist for {b}|Draft an announcement for {a}|List four facts about {a}|What is the history of {b}?|When was the invention of {a}?|Name the inventor of {a}|How much does {a} cost?|How long has {a} existed?|How many people study {b}?|Is the practice of {a} safe?|Could a beginner start with {a}?|Should children learn {a}?|What can you do with {b}?|Suggest an activity involving {a}'),
('001','What causes variation in {a}?|Show me how to learn {a}|Explain the principles of {b}|Why is the use of {a} controversial?|How can a beginner use {b}?|How was {b} discovered?|What are the reasons for declining interest in {a}?|Why does a company choose {b}?|Describe the mechanism of {a}|How do experts practice {a}?|What makes a good example of {a}?|Teach a child about {b}'),
('100','What did they invent?|How often is it used in {b}?|How far did she travel?|How many of those are still available?|How old was he?|How much time would this need?|Would that help?|Who works there?|Only the year please|The nearest location please|Just the total amount|The price of the other model|Which is the best one?|When does the next session start?|Tell me their names|List those again|Did either succeed?|What is the deadline?|What country was that in?|And for {b} too'),
('101','What caused this change?|How would those work with {a}?|Explain the consequences for them|What makes these better for {a}?|Why did they choose {a}?|Tell me how it started|Explain the issues there|Show how this connects to {b}|What are the differences between them?|How can he do that?|What makes the previous choice useful?|Why was the other method abandoned?'),
('110','Use more detail in the conclusion|Put the items in a list|Take out the introduction|Switch the order of the sections|Replace the name with {a}|Make the note easier to follow|Give it a sharper focus|Keep the deadline and change the venue|Drop the first paragraph|Use a lighter style|Use less jargon|Combine the sections|Leave the dates but remove the quotes|Make this sound more confident|Change the subject to {b}|Move the figures to the end|Turn the draft into a memo|Edit the heading|Use fewer words|Revise the last example|Add the date|Cut the paragraph in half|Make that more relevant to {b}')]
TRAIN += [
('101','Explain the third selection|Why did the first approach fail?|How does the last item work?|What made the final suggestion different?|Why was the earlier version rejected?|Compare the first two|How would the second strategy affect {a}?|Why choose the other one?'),
('100','Could we pick the third?|Does the last include {b}?|How many use the first method?|Who suggested the next one?|What is the middle choice?|Tell me the second number'),
('110','Move the fourth section|Delete the third line|Keep the first and edit the last|Rewrite the second sentence|Make the next paragraph shorter'),
('001','Why was the first use of {a} important?|Explain the history of {b}|How does a {b} project work?')]
TRAIN += [
('001','How do researchers in {a} support one another?|Why do teams in {b} challenge each other?|How do two schools of {a} differ?|Explain your favorite technique in {b}|How do the two types of {a} work?'),
('101','How do they affect one another in {a}?|Why do the three differ?|How do the four interact in {b}?|Why are the two similar?|Compare the pair|Explain your decision about {a}|Explain our approach to {b}|Walk me through your rationale|Why is your recommendation better for {a}?'),
('100','Which of the three?|Do the two work together?|What was your recommendation for {a}?|Can I see your solution?')]
TRAIN += [
('100','Which material did we choose?|Where did I put the schedule?|What amount did you quote?|How many items did we list?|Which day did I suggest?|What price have you suggested?|When did you propose meeting?|What did you call our {a} project?'),
('101','Why did you select {a}?|How did you choose between them?|Why did we use {b}?'),
('000','Where did people develop {a}?|When did {b} begin?|Which year did the study of {a} start?')]
TEST = [
('000','List uses of {b}|Give a one-line definition of {a}|Write a headline about {b}|What does {a} mean?'),
('001','How exactly does {b} function?|Why might someone prefer {b} to {a}?|Help me understand {a}|Break down how {b} works'),
('100','And for {b} too?|Was it expensive?|Who was responsible for that?|Which of those fits {b} best?'),
('101','Why would that be true?|How would it compare with {b}?|Explain why it matters|How could I apply that to {b}?'),
('110','Rephrase it more politely|Shorten the opening|Swap in {b} for {a}|Keep everything except the ending')]
TOPICS='steel,cloud storage,storytelling,watercolor,wind power,agriculture,photography,shipping,pottery,animation,geometry,solar panels,public transit,handwriting,recycling,architecture,robotics,cartography,composting,glass,software testing,television,glassblowing,printing,concrete,forecasting,gardening,synthetic rubber,packaging,woodworking,irrigation,acoustics,ceramics,digital art,radio,beekeeping,hydropower,weaving,graphite,bookbinding'.split(',')


def rows(test):
    rng=np.random.default_rng(314+test)
    topics='jazz,astronomy,industrial design,carbon fiber,gliding,railways,battery storage,fermentation'.split(',') if test else TOPICS
    records=[]
    for target, templates in TEST if test else TRAIN:
        for template in templates.split('|'):
            for a in topics:
                b=rng.choice([t for t in topics if t!=a])
                for lead in (['','If you can, '] if test else ['','Please ','Can you ']):
                    q=lead+template.format(a=a,b=b)
                    prev=rng.choice(['Tell me about {}','Write two lines about {}','Compare {} to '+b]).format(a)
                    records.append((q,prev,target,template))
    q,prev,y,groups=zip(*records)
    return p.features(q,prev),np.array([list(t) for t in y],np.float32),groups


def train(x,y):
    rng=np.random.default_rng(552)
    w=rng.normal(0,.15,(x.shape[1],32)).astype('f')
    v=rng.normal(0,.15,(32,3)).astype('f')
    b=np.zeros(32,'f')
    c=np.zeros(3,'f')
    for _ in range(45):
        for ix in np.array_split(rng.permutation(len(x)),64):
            z=np.tanh(x[ix]@w+b)
            error=(p.predict(x[ix],(w,b,v,c))-y[ix])/len(ix)
            delta=(error@v.T)*(1-z*z)
            w-=.22*(x[ix].T@delta+.00025*w)
            b-=.22*delta.sum(0)
            v-=.22*(z.T@error+.00025*v)
            c-=.22*error.sum(0)
    return w,b,v,c


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('output',type=Path)
    args=ap.parse_args()
    x,y,g=rows(False)
    # Deduplicate synthetic inputs before splitting by phrasing family.
    groups=np.unique(g,return_inverse=True)[1]
    ids=np.unique(np.column_stack((x,y)),axis=0,return_index=True)[1]
    np.random.default_rng(202).shuffle(ids)
    x,y,groups=x[ids],y[ids],groups[ids]
    mat=np.column_stack((np.arange(len(x)),groups,x,y[:,0]))
    mat[:,2:-1]=np.round(mat[:,2:-1]*10000)
    np.savetxt(args.output/'decisions.csv',mat,fmt='%d',delimiter=',',
        header='id,family,'+','.join('f'+str(i) for i in range(x.shape[1]))+',needs_context',comments='')
    w,b,v,c=train(x,y)
    np.savez(args.output/'tiny_policy.npz',w=w,b=b,v=v,c=c,heads=p.HEADS)
    a,t,_=rows(True)
    scores=p.predict(a,(w,b,v,c))
    print(len(x),'training rows;',len(a),'held-out cases',p.HEADS)
    print('accuracy',((scores>.5)==t).mean(0))
    print('precision at .93',((scores>.93)*t).sum(0)/np.maximum(1,(scores>.93).sum(0)), 'selected',(scores>.93).sum(0))
