import tempfile
from datetime import date
from pathlib import Path
from unittest import TestCase

from .build import read_cards
from .retrieve import Index, briefs

ROOT=Path(__file__).parent


class TriviaIndex(TestCase):
    def test_year_disambiguates_award_name(self):
        index=Index(read_cards(ROOT/'facts.tsv'))
        self.assertEqual(index.rank('Grammy Album of the Year 2024',1)[0]['event'],'grammy24')
        self.assertEqual(index.rank('Grammy Album of the Year 2026',1)[0]['event'],'grammy26')

    def test_nvidia_claim_types_and_freshness(self):
        files=ROOT/'briefs.jsonl'
        query='NVIDIA New York attorney general investigation'
        available=briefs(files,query,date(2026,12,19))
        self.assertEqual(available[0]['kind'],'reported investigation')
        self.assertFalse(available[0]['refresh_required'])
        expired=briefs(files,query,date(2026,12,20))
        self.assertTrue(expired[0]['refresh_required'])
        earlier=briefs(files,query,date(2026,12,15))
        self.assertFalse(any(row['id']=='nvidia-ny-2026' for row in earlier))

    def test_training_and_testing_cannot_share_event(self):
        cards=(ROOT/'facts.tsv').read_text().splitlines()
        with tempfile.TemporaryDirectory() as tmp:
            mixed=Path(tmp)/'mixed.tsv'
            mixed.write_text('\n'.join([cards[0],cards[1],cards[1].replace('train\t','test\t',1)]))
            with self.assertRaisesRegex(ValueError,'crosses'):
                read_cards(mixed)
