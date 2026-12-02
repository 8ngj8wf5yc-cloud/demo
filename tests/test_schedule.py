import unittest
from main import schedule, validate, metrics, anneal, make_data

class SchedulingTests(unittest.TestCase):
    def test_release_turnover_and_overtime(self):
        jobs = {'A':dict(duration_min=60, earliest_start_min=30),
                'B':dict(duration_min=400, earliest_start_min=0)}
        rows = schedule([['A', 'B'], []], jobs)
        self.assertEqual([(r['start'],r['end']) for r in rows], [(30,90),(105,505)])
        validate(rows,jobs)
        self.assertEqual(metrics(rows),dict(makespan_min=505,overtime_min=25,objective=530))

    def test_validator_rejects_conflicts_and_duplicates(self):
        jobs = {'A':dict(duration_min=60, earliest_start_min=0),
                'B':dict(duration_min=60, earliest_start_min=0)}
        rows = [dict(surgery_id='A',room=1,start=0,end=60),dict(surgery_id='B',room=1,start=60,end=120)]
        with self.assertRaises(ValueError): validate(rows,jobs)
        with self.assertRaises(ValueError): validate(schedule([['A','A'],[]],jobs),jobs)

    def test_optimization_reproducible_and_valid(self):
        jobs={j['surgery_id']:j for j in make_data(41)}
        rows,history=anneal(jobs,7,300)
        self.assertEqual((rows,history),anneal(jobs,7,300))
        validate(rows,jobs)
        self.assertTrue(all(b<=a for a,b in zip(history,history[1:])))

if __name__ == '__main__': unittest.main()
