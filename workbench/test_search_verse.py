import json
import unittest
from unittest.mock import Mock
from listing_check import match
from verse import compose

class SearchVerse(unittest.TestCase):
    def test_one_offer(self):
        q='used cameras available in Helena MT under $750'
        offer=dict(priceCurrency='USD',price=649,availability='https://schema.org/InStock',
            itemCondition='UsedCondition',availableAtOrFrom=dict(address=dict(addressLocality='Helena',addressRegion='MT')))
        def page(*offers):
            return '<script type="application/ld+json">'+json.dumps({'@type':'Product','name':'Camera 7','offers':list(offers)})+'</script>'
        self.assertIn('649',match(q,page(offer)))
        for field,value in [('price',750),('itemCondition','NewCondition'),('priceCurrency','EUR'),
                            ('availableAtOrFrom',{}),('availability','OutOfStock')]:
            self.assertFalse(match(q,page(dict(offer,**{field:value}))))
        self.assertFalse(match(q,page(dict(offer,price=800),dict(offer,availability='SoldOut'))))
        self.assertFalse(match(q.replace('cameras','radios'),page(offer)))
        self.assertFalse(match(q.replace('Helena','Billings'),page(offer)))
    def test_poem(self):
        prior=[dict(user='Write a poem about bread',assistant='one\ntwo\nthree\nfour')]
        draft=Mock(side_effect=['A\nB\nC\nD','We ate\n\nthe last\ncrumb'])
        self.assertIn('crumb',compose('Another one',prior,draft))
        self.assertEqual(draft.call_count,2)
        self.assertNotEqual(draft.call_args_list[0].args[0],draft.call_args_list[1].args[0])
        self.assertIsNone(compose('Explain the poem',prior,draft))
        self.assertIsNone(compose('Another one',[],draft))
    def test_requested_form(self):
        draft=Mock(return_value='a\nb\nc\nd')
        self.assertEqual(compose('Write a poem in four lines',[],draft),'a\nb\nc\nd')
        self.assertNotIn('Try ',draft.call_args.args[0])

class GenreWriting(unittest.TestCase):
    def test_genres(self):
        from verse import lyrics,lyric_form
        for genre in ('rap','pop','country','folk'):
            self.assertEqual(lyric_form(f'Write a {genre} song about a dog'),genre)
        for other in ('Explain rap music','Write a hook for React','Write a poem','Write a country song app'):
            self.assertFalse(lyric_form(other))
        draft=Mock(side_effect=['same\n'*4,'We move\nnew shoes\nlast train\nloose change'])
        self.assertEqual(len(lyrics('Write a 4-line rap about a train',draft).splitlines()),4)
        self.assertNotEqual(draft.call_args_list[0].args[0],draft.call_args_list[1].args[0])

    def test_cast_precedence(self):
        from longform import creative_direction
        self.assertNotIn('new characters',creative_direction('Write a story about a person named Kai.'))
        self.assertIn('supplied names',creative_direction('Write a story about a farmer. End at dawn.'))
