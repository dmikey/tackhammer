import unittest
from unittest.mock import patch
import reference_context as context
from compare_sources import public_question
from trivia.reference import respond

class Context(unittest.TestCase):
    def test_carry_and_replace(self):
        for relation in ['capital','population','chemical symbol','currency','official language','atomic number','largest city','author','director','founder']:
            for subject in ['France','Japan','New Zealand','Mexico','Brazil','Canada','Australia','Poland','Spain','Italy']:
                for lead in ['What about ','How about ','And ','I meant ']:
                    history=[dict(user=f"What's the {relation} of Peru?"),dict(user='And Germany?')]
                    self.assertEqual(context.frame(lead+subject+'?',history),(relation,subject,False))
    def test_reset(self):
        history=[dict(user='Who wrote Hamlet?')]
        self.assertEqual(context.frame('And Macbeth?',history),('wrote','Macbeth',True))
        self.assertEqual(context.frame('And The Tempest?',history),('wrote','The Tempest',True))
        for other in [dict(user='Tell me a story'),dict(user='Who wrote Hamlet?',attachments=['text']),dict(user='Find my calendar')]:
            self.assertIsNone(context.frame('And Macbeth?',history+[other]))
        for text in ['What about my private draft?', 'Write a poem', 'How about our password?', 'Who created the attached file?']:
            self.assertIsNone(context.frame(text,history))
    def test_public_scope(self):
        req=dict(operation='chat',network_allowed=True,permissions='Auto',browser_page=False)
        for q in ['Who composed The Magic Flute?', 'Who invented the telephone?','Who discovered penicillin?', 'Where were the Olympics held in 2012?', 'Which scientist discovered radium?', 'Who won the 2025 championship?', 'Can you tell me what is a neutron star?']:
            self.assertTrue(public_question(dict(req,instruction=q)),q)
            self.assertFalse(public_question(dict(req,instruction=q,network_allowed=False)))
        for q in ['Who wrote my account notes?', 'What is our client password?', 'Who created this file?', 'Tell me about her', 'How about another one?', 'Please draft a reply']:
            self.assertFalse(public_question(dict(req,instruction=q)),q)
    def test_multiple_year_swaps(self):
        req=dict(operation='chat',mode='Automatic',instruction='No, I meant 2025',history=[
            dict(user='Who won the Nobel Peace Prize in 2025?'),dict(user='And 2026?')])
        self.assertIn('2025',respond(req,lambda *args:None,print)['answer'])
        req['history'].append(dict(user='Write a letter'))
        self.assertIsNone(respond(req,lambda *args:None,print))

class Attribution(unittest.TestCase):
    def test_distractors(self):
        from compare_sources import matches_subject
        for prop,topic,other in [('capital','Canada','Australia'),('atomic number','Copper','Nickel'),('currency','Japan','Peru'),('population','London','Paris')]:
            q=f'What is the {prop} of {topic}?'
            for line in [f"The {prop} of {other} is different from {topic}.",f"{other}’s {prop} is different from {topic}.",f"Option B: The {prop} of {topic} is unknown."]:
                self.assertFalse(matches_subject(q,line))
            self.assertTrue(matches_subject(q,f"{topic}’s {prop} is given below."))
            self.assertTrue(matches_subject(q,f"The {prop} of {topic} is given below."))

    def test_ambiguous_credits(self):
        import tempfile,sqlite3
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'library.sqlite'
            with context.closing(sqlite3.connect(path)) as db:
                db.execute('CREATE TABLE pages(title TEXT,body TEXT)')
                for i,who in enumerate(['Avery','Robin']):
                    db.execute('INSERT INTO pages VALUES (?,?)',(f'Sunrise ({who})',f'Sunrise is a painting by {who}.'))
                    db.commit()
                    match=context.find(path,i,'painted','Sunrise',True)
                    if i:self.assertIsNone(match)
                    else:self.assertIn('Avery',match[1])

class CatalogTests(unittest.TestCase):
    def test_no_ambiguous_or_uncredited_remakes(self):
        from film_reference import index
        movie=dict(Title="Example",Director="L. Smith")
        self.assertEqual(index([movie])['example'],('Example','L. Smith'))
        for alt in ('R. Brown',None):
            self.assertEqual(index([movie,dict(Title="EXAMPLE",Director=alt)]),{})
    def test_untrusted_cache(self):
        import tempfile
        from pathlib import Path
        from film_reference import director
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/'film.json'
            self.assertIsNone(director(path,'Example'))
            path.write_text('[{"Title":"Example","Director":"A. Smith"}]')
            self.assertIsNone(director(path,'Example'))

class InverseRelation(unittest.TestCase):
    def test_order_and_scope(self):
        from pathlib import Path
        import tempfile
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/"db"
            with context.closing(context.sqlite3.connect(path)) as db:
                db.execute("CREATE TABLE pages(title TEXT,body TEXT)")
                db.execute("CREATE VIRTUAL TABLE terms USING fts5(title,body)")
                for i,phrase in enumerate(["largest city and the capital", "capital and largest city","largest city but not the capital", "former capital"]):
                    db.execute("DELETE FROM terms")
                    db.execute("INSERT INTO terms VALUES (?,?)",("Vale",f"Vale is the {phrase} of Northland, with a population of 400."))
                    db.commit()
                    answer=context.find(path,i,'capital','Northland',False)
                    self.assertEqual(bool(answer),i<2)

class Remakes(unittest.TestCase):
    def test_both_versions_and_links(self):
        from pathlib import Path
        import tempfile
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/"db"
            with context.closing(context.sqlite3.connect(path)) as db:
                db.execute("CREATE TABLE pages(title TEXT,body TEXT)")
                for year,who in [(1991,"Lee"),(2011,"Rae")]:
                    db.execute("INSERT INTO pages VALUES (?,?)",(f'Moons ({year} movie)', f'Moons is a {year} movie directed by {who}.'))
                db.commit()
            result=context.find(path,1,'directed','Moons',True)
            for i,who in enumerate(['Lee','Rae']):
                self.assertIn(who,result['answer'])
                self.assertIn(str(1991+20*i),result['links'][i]['url'])

class CatalogEvidence(unittest.TestCase):
    def test_catalog_integrity(self):
        import tempfile
        import reference_catalogs
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            for relation,filename in [('currency','countries.json'),('directed','top.csv')]:
                self.assertIsNone(reference_catalogs.lookup(root,relation,'Example'))
                (root/filename).write_text('malformed')
                self.assertIsNone(reference_catalogs.lookup(root,relation,'Example'))

    def test_indexed_sources(self):
        with context.closing(context.sqlite3.connect(':memory:')) as db:
            db.execute('create virtual table terms using fts5(title,body)')
            db.execute('insert into terms values (?,?)',('Elements','atomic symbol !Atomic Number !Name !Symbol !Group |- |3 |Lithium |Li |1 |- |4 |Beryllium |Be |2'))
            self.assertIn('Li.',context.element_table(db,'chemical symbol','lithium')[1])
            self.assertIsNone(context.element_table(db,'chemical symbol','Lith'))
            db.execute('insert into terms values (?,?)',('Rowan Avery','Rowan Avery is a writer. She wrote books including Moss Road, Ice Hill, and The River.'))
            self.assertEqual(context.bibliography(db,'Ice Hill')[0],'Rowan Avery')
            self.assertIsNone(context.bibliography(db,'Moss Road West'))
            db.execute('insert into terms values (?,?)',('Lee Coe','Lee Coe is a novelist. He wrote novels including Ice Hill, Willow, and Oak.'))
            self.assertIsNone(context.bibliography(db,'Ice Hill'))

class LocalAttribution(unittest.TestCase):
    def test_private_words_need_exact_local_source(self):
        with context.closing(context.sqlite3.connect(':memory:')) as db:
            db.execute("CREATE TABLE pages(title TEXT,body TEXT)")
            db.execute("INSERT INTO pages VALUES ('A Private Place','A Private Place is a book by Zed.')")
            q='Who wrote A Private Place?'
            self.assertIsNone(context.frame(q,[]))
            self.assertIsNone(context.frame('Who wrote my private letter?',[],db))
            self.assertEqual(context.frame(q,[],db),('wrote','A Private Place',True))
            self.assertEqual(context.frame('And another book?',[dict(user=q)],db)[0],'wrote')
            self.assertIsNone(context.frame('And another book?',[dict(user=q,attachments=['sample'])],db))

    def test_trailing_caption(self):
        self.assertEqual(context.clean('A is an element. Its symbol is X. caption]]'),'A is an element. Its symbol is X.')

class ExactCalculation(unittest.TestCase):
    def test_recomputed_and_bounded(self):
        for n in range(1,50):
            self.assertEqual(context.calculation(f'What is {n} times {n+3}?',[]),str(n*(n+3)))
            self.assertEqual(context.calculation(f"What's the square root of {n*n}?",[]),str(n))
        history=[dict(user='square root of 36'),dict(user='And 49?')]
        self.assertEqual(context.calculation('How about 81?',history),'9')
        for other in [dict(user="Tell a story."),dict(user='And 64?',attachments=['file'])]:
            self.assertIsNone(context.calculation('And 81?',history+[other]))
        self.assertIsNone(context.calculation('square root of 10',[]))
        self.assertIsNone(context.calculation('evaluate 3*4 and post the result',[]))

    def test_conflicting_biographies(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/'db'
            with context.closing(context.sqlite3.connect(path)) as db:
                db.execute('create virtual table terms using fts5(title,body)')
                for i,name in enumerate(['Robin','Parker']):
                    db.execute('insert into terms values (?,?)',(name,f'{name} was the first person to cross the channel.'))
                    db.commit()
                    self.assertEqual(bool(context.identification(path,'Who was the first person to cross the channel?')),i==0)

class Abbreviations(unittest.TestCase):
    def test_place_name(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/'db'
            with context.closing(context.sqlite3.connect(path)) as db:
                db.execute("CREATE TABLE pages(title TEXT,body TEXT)")
                db.execute("INSERT INTO pages VALUES (?,?)",("Example","Example is a country. Its capital is St. Agnes. It has a harbour."))
                db.commit()
            self.assertEqual(context.find(path,0,"capital","Example",False)[1],"Example’s capital is St. Agnes.")

class EventHistory(unittest.TestCase):
    def test_through_date(self):
        turns=[dict(user='Who was the first woman to reach the summit?'),dict(user='When was that?')]
        self.assertEqual(context.ordinal_role('Who came third?',turns),('third','woman to ','reach','the summit'))
        self.assertIsNone(context.ordinal_role('Who came third?',turns+[dict(user='Change the topic')]))
        self.assertIsNone(context.ordinal_role('Who came third?',[dict(turns[0],attachments=['file'])]))
        self.assertIsNone(context.ordinal_role('Who won the race third?',turns))
