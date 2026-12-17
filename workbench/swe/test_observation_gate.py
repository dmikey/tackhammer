import unittest
from observation_gate import probability,decide,calibrate
from peer_conversion import alternatives


class Observation(unittest.TestCase):
    model=dict(intercept=-1,coefficients={'missing':2},threshold=.5)

    def test_binary_and_scope(self):
        self.assertIsNone(probability('Missing',self.model))
        self.assertEqual(decide('protocol','Missing\nEvidence: traced',self.model),'protocol')
        self.assertEqual(decide('guard','A\nEvidence: MISSING, missing.',self.model),'abstain')
        self.assertEqual(probability('A\nEvidence: MISSING, missing.',self.model),
                         probability('B\nEvidence: missing',self.model))

    def test_no_unsupported_calibration(self):
        self.assertEqual(calibrate([],self.model),.5)
        self.assertEqual(calibrate([('guard','\nEvidence: traced','guard')],self.model),.5)

    def test_protect_correct_decisions(self):
        records=[('guard','\nEvidence: traced','guard'),('abstain','\nEvidence: missing','guard')]
        cut=calibrate(records,self.model)
        scored=dict(self.model,guard_threshold=cut)
        for label,text,pred in records:
            self.assertEqual(decide(pred,text,scored),label)


class Peer(unittest.TestCase):
    source="""from .helpers import parse, _parse
class Box:
    def matches(self, item):
        item = parse(item)
        return item
    def compare(self, item):
        item = _parse(item)
        return item
"""
    def proposals(self,source):
        return list(alternatives(source,'matches should avoid conversion to strings','item = parse(item)','item = parse(str(item))'))

    def test_peer(self):
        [(label,_,edited)]=self.proposals(self.source)
        self.assertEqual(label,'siblings')
        self.assertEqual(edited.count('item = _parse(item)'),2)

    def test_missing_evidence(self):
        self.assertFalse(self.proposals(self.source.replace(', _parse','')))
        self.assertFalse(self.proposals(self.source.replace('_parse(item)','_parse(self)')))
        self.assertFalse(self.proposals(self.source.replace('matches','check')))
