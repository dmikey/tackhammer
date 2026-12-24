import unittest
from pdf_context import page_context


class PDFContextTests(unittest.TestCase):
    def test_short_preserves_page_numbers(self):
        data = page_context(['First', '', 'Last'], lambda s:True, None)
        self.assertIn('[Page 1]',data)
        self.assertIn('[Page 3]',data)
        self.assertTrue(data.endswith('Last'))

    def test_long_preserves_late_evidence(self):
        seen = []
        def summarize(chunk,i,n):
            self.assertLessEqual(len(chunk),128)
            seen.append(chunk)
            return 'last' if 'last' in chunk else 'note'
        result = page_context(['a '*1100, 'last'], lambda s:len(s)<=128, summarize)
        self.assertIn('last', result)
        self.assertGreater(len(seen),10)
        self.assertTrue(any('[Page 2]' in page for page in seen))

    def test_direct_evidence_survives_repeated_material(self):
        from pdf_context import excerpts
        pages = ['The team reviewed the schedule.'] * 119 + ['The team finished 63 bridges in June.']
        evidence = excerpts(pages, 'When were the bridges finished by the team?')
        self.assertIn('[Page 120] The team finished 63 bridges in June.',evidence)

    def test_unreadable(self):
        with self.assertRaises(ValueError):
            page_context(['','  '], lambda s:True,None)

    def test_overview_keeps_late_evidence_without_model_reductions(self):
        from pdf_context import quick_context
        pages = [f'Section {n}\n' + 'body '*800 + f'\nEnd {n}' for n in range(1,14)]
        pages[-1] += '\nPayment is due Friday.'
        context, sampled = quick_context(pages, 'Whats in this PDF?', lambda s:len(s)<=7000)
        self.assertTrue(sampled)
        for n in range(1,14):
            self.assertIn(f'[Page {n}]',context)
        self.assertIn('Payment is due Friday.',context)
        self.assertIsNone(quick_context(pages,'Give a page-by-page review',lambda s:len(s)<=7000)[0])

    def test_middle_fact_and_sparse_pages(self):
        from pdf_context import quick_context
        pages = ['', '', 'abc '*1700 + 'Deadline May 11.' + 'xyz '*1800]
        body,_ = quick_context(pages,'What is the deadline?',lambda s:len(s)<=3800)
        self.assertIn('[Page 3]',body)
        self.assertIn('Deadline May 11.',body)
        self.assertNotIn('[Page 1]',body)
