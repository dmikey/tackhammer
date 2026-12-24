"""Fit a small offline composition-intent probe. No generation or tool selection."""
from pathlib import Path
import json,re
from vectors import encoder

def representation(text):
    return re.sub(r'\b\d+(?:,\d+)*[- ](?:words?|minutes?|pages?)\b',' ',text.lower()).strip()[:128]

def features(texts):
    import numpy as np
    words=[representation(t).split() for t in texts]
    views=[[' '.join(w[part]) for w in words] for part in (slice(None),slice(0,2),slice(-2,None),slice(-1,None))]
    return np.column_stack([encoder().encode(view) for view in views]+[np.ones(len(words))])

def fit():
    import numpy as np
    forms='epic|song lyrics|personal narrative|sermon|limerick|fairy tale|letter|memoir|fable|keynote|sonnet|essay|podcast script|monologue|ballad|sales pitch|radio play|article|poem|song|speech|novella|play|screenplay|lecture|toast|newsletter|tale|dialogue|story|chapter'.split('|')
    prompts=['Build a {}','A {}','An original {}','We would love a {}','Please make an {}','Put together a {}','Imagine a {}','Draft a {}','I want a {}','Produce a {}','Compose a {}','Make me a {}','We need a {}','Create a {}','A full {}','Give me a {}','Write an original {}','Can you craft a {}','Develop a {}']
    negatives=['What is a {}','Should I compose a {}','Research a {}','Can you find a {}','Debug the {}','Translate this {}','Convert the {}','Analyze the {}','Tell me what a {} is','Can you summarize this {}','Fix my {}','Edit the {}','Send a {}','How do I build a {}','Find the {}','Give me ideas for a {}','Draft a {} parser','Create a {} app','Review a {}']
    other='compiler|scraper|utility|indexer|command|class|package manager|web app|project|machine learning model|module|bot|web server|task list|test suite|report generator|package|database|API|plugin|web application|system prompt|CSS framework|calendar reminder|shell command|software library|calculator|Python module|browser extension|task scheduler|file|ticket|test case|website|spreadsheet|query|outline|table|list of ideas'.split('|')
    # Contrast the same subject in a creation, a transformation and a tool request.
    prompts += ['Please draft an extended {}','I need a {}','An imaginative {}','Help me create a {}',
                'Can you give me a {}','A moving {}','I would like a {}','Invent an original {}',
                'We need a heartfelt {}','Compose a funny {}','A dramatic {}','Tell me a {}']
    negatives += ['Is this {} any good','Who made this {}','Which {} is best','Why was the {} popular',
                  'Post the {}','Schedule this {}','Upload a {}','Shorten the {}','Proofread this {}',
                  'List existing {} examples','Generate {} metadata','Build a {} viewer','Create a tool for {}',
                  'Make a website about a {}','A database for {}','Compile this {}','Research the history of {}']
    forms += 'satire|comic strip|opening remarks|biography|narration|ceremonial tribute|stage show|chronicle|verses|love note|address|farce|musical|comedy routine|radio drama|personal reflection|travelogue|magazine feature|folk song|myth|musical performance|novel|tragedy|prose|fanfare|editorial|drama|opinion piece'.split('|')
    data={}
    for goals,items,label in [(prompts,forms,1),(negatives,forms,-1),(prompts,other,-1)]:
        for goal in goals:
            for item in items:data[representation(goal.format(item))]=label
    x=features(list(data))
    y=np.asarray(list(data.values()))
    weights=np.linalg.solve(x.T@x+.7*np.eye(x.shape[1]),x.T@y)
    return weights,len(data)

if __name__=='__main__':
    import sys
    weights,n=fit()
    Path(sys.argv[1]).write_text(json.dumps(dict(rows=n,weights=weights.round(7).tolist())))

def candidates(texts,weights):
    """An intent score cannot override a question, tool or transformation."""
    from longform import ACTION,COMMAND
    import numpy as np
    def eligible(t):
        if ACTION.search(re.sub(r'(?i)\b(?:podcast script|blog post)\b','content',t)) or COMMAND.search(t):return False
        if re.match(r'(?i)^(?:who|which|when|why|where|how|what|is|was|did|are|does|should|tell me about)\b',t):return False
        return not re.search(r'(?i)\b(?:edit|revise|shorten|analyze|compare|summarize|translate|rewrite|subscription|form|app|software|server|website|tool|API|parser|bot|function|program|debug|query|plugin|database)\b',t)
    return np.array([eligible(t) for t in texts]) & (features(texts)@weights>0)
