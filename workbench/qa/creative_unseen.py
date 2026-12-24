"""Fresh contrast pairs. Evaluate once before tuning on these."""
from creative_holdout import candidates,Path,sys,json
pairs=[
('An extended soliloquy about saving a theatre','How do I perform a soliloquy?'),
('Create a legend about the origin of tides','Make a legend for a map'),
('A spooky campfire tale','Rate my campfire tale'),
('I need a product launch narrative','I need a product launch calendar'),
('Give me an original sea shanty','Show me where sea shanties came from'),
('Write a heartfelt retirement tribute','Draft an RSVP form for a retirement party'),
('Please draft a radio comedy','Find a radio comedy on demand'),
('A long prose poem','Turn a poem into HTML'),
('A wedding blessing','Organize the wedding guest list'),
('An anniversary toast','What makes an anniversary toast good?'),
('Please create an imaginative origin myth','Send the myth to my class'),
('A personal reflection on parenthood','Design a personal finance spreadsheet'),
('Craft a dramatic courtroom exchange','Make a program that reads trial transcripts'),
('A long open letter','Proofread an open letter'),
('Compose a protest chant','Is this protest chant original?'),
('I need an original fantasy scene','Can you fix my scene transitions?')]
if __name__=='__main__':
    model=json.loads(Path(sys.argv[1]).read_text())
    print(model['rows'])
    for j,group in enumerate(zip(*pairs)):
        scores=candidates(group,model['weights'])
        missed=[q for q,s in zip(group,scores) if s!=bool(1-j)]
        print(len(group)-len(missed),'/',len(group),missed)
