"""Second, prospective set. Keep outside the training and tuning process."""
from tiny_policy import features, predict, weights, HEADS
import numpy as np

TEST = {
    '000': ['How many minutes are in a week?', 'Name an island in the Baltic.', 'What is a quasar?',
            'Do swallows migrate?', 'Can I grow basil on a windowsill?', 'List two percussion instruments.',
            'Compose an ode to mist.', 'Give me five ideas for a retirement party.'],
    '001': ['Why does metal expand when heated?', 'How do magnets repel each other?',
            'Teach me how a compass works.', 'Explain a mortgage in plain language.',
            'What makes autumn leaves change color?', 'Walk me through vacuum insulation.',
            'Compare trains with buses for commuting.', 'How can a fossil form?'],
    '100': ['Did she win?', 'How often do they meet?', 'And in Sweden?',
            'Which of those is older?', 'How far away is it?', 'Does the latter need power?',
            'Can we do that tomorrow?', 'Who else was there?'],
    '101': ['Why would she do that?', 'How are the two connected?', 'Why is the last one easier?',
            'What causes that noise?', 'How would they protect the device?', 'Explain your reasoning.',
            'How does the first compare to the third?', 'Why is it harder in summer?'],
    '110': ['Make it sound more upbeat.', 'Take out the footnotes.', 'Give the hero a new name.',
            'Change it to past tense.', 'Rewrite the last stanza.', 'Shorten the subtitle.',
            'Turn that into a checklist.', 'Keep the introduction but update the numbers.']
}

if __name__=='__main__':
    samples=[(label,q) for label,qs in TEST.items() for q in qs]
    x=features([q for _,q in samples],['We discussed a new project yesterday.']*len(samples))
    y=np.array([list(label) for label,_ in samples],int)
    out=predict(x,weights())>.5
    print(HEADS,(out==y).sum(0),'joint',int((out==y).all(1).sum()),'of',len(samples))
    for (label,q),row in zip(samples,out):
        actual=''.join(map(str,row.astype(int)))
        if actual!=label: print(label,actual,q)
