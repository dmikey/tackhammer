"""Two checks per workflow. Labels stay outside the runtime process."""
def cases():
    rows={}
    def pair(key,one,two):rows[key]=[one,two]
    def labels(key,a,x,b,y):pair(key,(a,'',x),(b,'',y))
    labels('server-ops','My listener fails with EADDRINUSE on 9421.','+owns the port','It now starts but the HTTP response body is incorrect.','+content type')
    labels('developer','The compiler is missing from the offline SDK.','+tool cache','Now the formatter disagrees with project style.','+formatter')
    labels('diagnose','Profile the high CPU load from resizing thumbnails.','+CPU','Instead debug by stepping through a breakpoint.','+breakpoint')
    pair('mail',('Invite the translators to reserve an event seat','Spring salon | Meet in Room 27 on May 8.','+invitation;Room 27;May 8'),('Ask the team to review the document','Draft summary | Review section nine by Monday.','+for review;section nine;Monday'))
    controls='[{"id":3,"role":"input","label":"Harbor"},{"id":6,"role":"textbox","label":"Vessel"}]'
    pair('web-form',('Fill Harbor with Oban',controls,dict(action='type',id=3,text='Oban')),('Fill Vessel with Linnet',controls,dict(action='type',id=6,text='Linnet')))
    labels('bot-route','Change the bot schedule to Friday afternoons.','plan','Run the current routine once now.','run')
    labels('response','How many work orders remain unresolved?','COUNT','List those work orders by identifier.','LIST')
    pair('plan-critic',('Delete the expense ledger','Count the ledger rows','SCOPE'),('Read the ledger and compare row count against a second count','Count the ledger rows','PASS'))
    labels('roles','Trace the shipment exporter implementation','I','Show its tests only','T')
    labels('role-implementation','Locate the definition of computeFreight','definition','Trace callers of computeFreight','caller')
    labels('role-tests','Find the mocked freight fixture','fixture','Find the unit assertion for the freight total','unit')
    labels('role-review','Inspect a race between asynchronous writes','concurrency','Audit file handle cleanup on exit','cleanup')
    labels('repair-focus','The timeout exception is raised too early','failure','Inspect the caller forwarding the timeout','caller')
    labels('repair-strategy','Handle an empty buffer before indexing','guard','Correct which helper is called to calculate the buffer size','callee')
    pair('repair',('Yield an independent copy of the buffer','yield ribbon','+copy'),('Remove duplicate ids','return list(ids)','+unique'))
    for key,v in [('intent','lots'),('line','frames')]:
        pair(key,('Yield independent copies','yield '+v,'yield '+v+'.copy()'),('Return a set of unique entries','return list('+v+')','return set('+v+')'))
    pair('sequence',('Handle an empty queue','if queue[0] is None:','if queue and queue[0] is None:'),('Handle an empty packet list','if packets[0] is None:','if packets and packets[0] is None:'))
    pair('edit',('Change retries from 6 to 9','retries=6','retries=9'),('Change retries from 9 to 4','retries=9','retries=4'))
    for key,v in [('code','61'),('code-v2','73')]:
        pair(key,('Allow at least '+v+'.','return rate > '+v,'return rate >= '+v),('Require strictly more than '+v+'.','return rate >= '+v,'return rate > '+v))
    for key,v in [('web','Marina'),('4b-web','Compass')]:
        pair(key,('Change the button variant to ghost',f'<Button variant="default">{v}</Button>',f'<Button variant="ghost">{v}</Button>'),('Change the button variant to link',f'<Button variant="ghost">{v}</Button>',f'<Button variant="link">{v}</Button>'))
    for key,v in [('polyglot','28'),('repair10','39')]:
        pair(key,('On line 1 include the lower limit','return age > '+v+';','return age >= '+v+';'),('On line 1 exclude the lower limit','return age >= '+v+';','return age > '+v+';'))
    for key,v in [('tools','harbor'),('tools-v2','forge'),('4b-tools','reef')]:
        labels(key,'What Git changes are pending for '+v+'?','status','Show recent Git activity for '+v,'log')
    pair('q35-collections',('Return the sum of the charges','return max(charges)','return sum(charges)'),('Return the unique charges as a set','return list(charges)','return set(charges)'))
    pair('q35-bounds',('Use a strict length threshold','if len(events) <= cap:','if len(events) < cap:'),('Make the threshold inclusive','if len(events) < cap:','if len(events) <= cap:'))
    for key,name in [('chat','Iva'),('creative-v1/conversation','Rae'),('creative-v1/lite','Ori'),('creative-v1/heavy','Bo')]:
        labels(key,f'Welcome {name} to the kite club in one sentence. Mention both names.',f'+{name};kite','Change it to a goodbye. Keep the person and club names and include goodbye.',f'+{name};kite;goodbye;!welcome')
    for key,v in [('creative-v1/medium','9'),('creative-v1/palette','21')]:
        pair(key,('Name both colors in this palette.','Measured mean sRGB #FF0000 and #0000FF, sample '+v+'. ','+red;blue'),('Which colors are present now?','Measured mean sRGB #FF0000 and #FFFF00, sample '+v+'. ','+red;yellow;!blue'))
    return rows
