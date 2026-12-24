import unittest
from inference.prose_loop import ProseMonitor, cycle


class ProseTests(unittest.TestCase):
    def feed(self, text, prompt='Explain this', batch=1):
        m = ProseMonitor(prompt, ''.join, lambda _: None)
        for n in range(1, len(text)+1, batch):
            if m(list(text[:n])) is False:
                self.assertLess(n, len(text))
                return m.prefix

    def test_chat(self):
        for phrase in ('docker-compose, docker-compose.yml, ', 'one more item, ',
                       'Encore et encore. ', '🌍世界', 'na', 'a', '• Same sentence.\n'):
            for batch in (1, 7):
                self.assertEqual(self.feed('Useful paragraph.\nHere is '+phrase*40, batch=batch),
                                 'Useful paragraph.', phrase)

    def test_preserve(self):
        for text in ('```py\n'+'print(1)\n'*30+'```', '{"a":['+'"x",'*40+'0]}',
                     '| title |\n'+'| text |\n'*40, '    '+'call(); '*30,
                     'A different phrase. '*3, '-'*600, '`'+'word '*40+'`'):
            self.assertIsNone(self.feed(text))
        self.assertIsNone(self.feed('hello '*50, 'Repeat hello 50 times'))

    def test_repeated_paragraph(self):
        paragraph = "First sentence. A second sentence gives some more detail. And the last one ends here. "
        self.assertEqual(self.feed("A clean introduction. "+paragraph*6,batch=7),"A clean introduction.")
        self.assertIsNone(self.feed("Before. "+paragraph*3+"A new ending."))
        self.assertIsNone(self.feed("```text\n"+paragraph*6+"```"))

    def test_cost(self):
        self.assertIsNone(cycle(list(range(4000))))
        self.assertEqual(cycle(list(range(48))*4), 0)
        self.assertIsNone(cycle([1]*23))
        self.assertEqual(cycle([1]*24), 0)

    def test_unfinished_periodic_list(self):
        from inference.prose_loop import short_list_limit
        prompt='Transform [3, 2, 1] into adjacent differences. Return the list only.'
        bound=short_list_limit(prompt)
        self.assertIsNotNone(bound)
        monitor=ProseMonitor(prompt,''.join,lambda _:None,list_limit=bound)
        self.assertIsNone(monitor(list('[1, 1, 1]')))
        self.assertIsNone(monitor(list('['+'1, '*40+']')))
        self.assertFalse(monitor(list('['+'1, '*100)))
        self.assertTrue(monitor.list_loop)
        self.assertEqual(monitor.prefix,'')
        for request in ('Repeat [7] into a list 80 times', 'Pad [1,2] into a long list',
                        'Write a list of 100 numbers from [2]', 'Sort [4,2] and [8,9] as a list'):
            self.assertIsNone(short_list_limit(request))
        self.assertIsNone(self.feed('['+'1, '*100))

    def test_numeric_cycle_after_structured_output(self):
        from inference.prose_loop import short_list_limit
        prompt='Reorder the fields of `ac:bd:ef`. Output exactly one separated string.'
        monitor=ProseMonitor(prompt,''.join,lambda _:None,list_limit=short_list_limit(prompt))
        self.assertFalse(monitor(list('bd:ef:ac '+ '1, 4, '*90)))
        self.assertTrue(monitor.list_loop)
        for text in ('{"items":['+'1, '*120,'```json\n'+'1, '*120,'words, '*125):
            monitor=ProseMonitor(prompt,''.join,lambda _:None,list_limit=short_list_limit(prompt))
            monitor(list(text))
            self.assertFalse(monitor.list_loop)
