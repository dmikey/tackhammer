import bz2
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

import engine
import offline_library
from table_tool import inspect


class LocalDataTests(unittest.TestCase):
    def setUp(self):
        folder=TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root=Path(folder.name).resolve()

    def test_csv_live(self):
        file=self.root/'p.csv'
        request=dict(operation='table',relative=file.name,root=str(self.root),instruction='mean')
        file.write_text('\ufeffname,value\n"one, two",0.1\nsecond,0.2\nthird,\n')
        self.assertIn('1 blank, 2 numeric, sum 0.3, mean 0.15',engine.handle(request)['answer'])
        file.write_text('name,value\na,100')
        self.assertIn('sum 100',engine.handle(request)['answer'])
        (self.root/'link.csv').symlink_to(file)
        for path in ('../p.csv','link.csv','.secret.csv'):
            with self.assertRaises(ValueError): inspect(self.root,path,'')

    def test_excel_csv_dialect(self):
        for prefix in ('', '\ufeffsep=;\r\n'):
            (self.root/'region.csv').write_text(prefix+'Site;Total\n"Isle, north";3\n"West; end";5\n')
            answer=inspect(self.root,'region.csv','Total')
            self.assertIn('sum 8, mean 4',answer)
            self.assertIn('West; end',answer)

    def test_sheets(self):
        with ZipFile(self.root/'book.xlsx','w') as z:
            z.writestr('xl/workbook.xml','<workbook xmlns:r="rel"><sheets><sheet name="Sales" r:id="a"/><sheet name="Other" r:id="b"/></sheets></workbook>')
            z.writestr('xl/_rels/workbook.xml.rels','<r><l Id="a" Type="rel/worksheet" Target="worksheets/sheet1.xml"/><l Id="b" Type="rel/worksheet" Target="worksheets/sheet2.xml"/></r>')
            z.writestr('xl/sharedStrings.xml','<sst><si><t>Amount</t></si></sst>')
            z.writestr('xl/worksheets/sheet1.xml','<worksheet><sheetData><row><c t="inlineStr"><is><t>Name</t></is></c><c t="s"><v>0</v></c></row><row><c r="B2"><v>42</v></c></row><row><c r="B3"><f>1+1</f><v>2</v></c></row></sheetData></worksheet>')
        self.assertIn('Sales, Other',inspect(self.root,'book.xlsx',''))
        answer=inspect(self.root,'book.xlsx','Sales totals')
        self.assertIn('Amount — 0 blank, 1 numeric, sum 42,',answer)
        self.assertIn('Name — 2 blank',answer)

    def test_invalid_sheet_references(self):
        for cell in ('<c r="A1"/>','<c r="C0"/>','<c t="s"><v>-1</v></c>'):
            with self.subTest(cell=cell):
                with ZipFile(self.root/'invalid.xlsx','w') as z:
                    z.writestr('xl/workbook.xml','<workbook xmlns:r="rel"><sheets><sheet name="Units" r:id="a"/></sheets></workbook>')
                    z.writestr('xl/_rels/workbook.xml.rels','<r><l Id="a" Type="rel/worksheet" Target="worksheets/sheet1.xml"/></r>')
                    z.writestr('xl/sharedStrings.xml','<sst><si><t>Amount</t></si></sst>')
                    z.writestr('xl/worksheets/sheet1.xml','<worksheet><sheetData><row><c r="A1"><v>7</v></c>'+cell+'</row></sheetData></worksheet>')
                with self.assertRaises(ValueError):
                    inspect(self.root,'invalid.xlsx','')

    def test_index(self):
        import vectors
        if not vectors.encoder(): self.skipTest('Requires local embeddings')
        dump=self.root/'test.bz2'
        page='<title>Planets</title>\n<ns>0</ns>\n<text xml:space="preserve">Planets are large objects in space. They orbit a star and can have their own moons.</text>'
        dump.write_bytes(bz2.compress(page.encode()))
        db=self.root/'test.sqlite'
        offline_library.build(dump,db)
        self.assertEqual(offline_library.lookup('What are planets?',db)[0][0],'Planets')
        self.assertFalse(offline_library.lookup('Write a poem about planets',db))
        self.assertFalse(offline_library.search('Unknown galaxy',db))
