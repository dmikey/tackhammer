"""Build a text-only training table without identifiers, model outputs or evaluation reports."""
import csv,random
import observation_pairs,threshold_teacher,absence_teacher,repair_calibration,guard_teacher,clean_teacher


def dataset():
    unique={}
    for teacher in (observation_pairs,threshold_teacher,absence_teacher,repair_calibration,guard_teacher,clean_teacher):
        for label,report in teacher.examples('train'):
            if '\nEvidence:' not in report:continue
            text=report.rsplit('\nEvidence:',1)[-1].strip()
            target=int(label=='abstain')
            if text and unique.setdefault(text,target)!=target:
                raise ValueError('Conflicting labels')
    rows=list(unique.items())
    random.Random(174).shuffle(rows)
    return rows


if __name__=='__main__':
    import sys
    w=csv.writer(sys.stdout)
    w.writerow(['observation','insufficient'])
    w.writerows(dataset())
