"""Boundary checks only. All synthetic inputs are in memory and never enter the study."""
from evaluate import judge,label,metrics,dt,resolve,Counter,iristime
import unittest
class Rules(unittest.TestCase):
    def setUp(self):
        self.s=iristime('2612171904')
    def shift(self,n):
        return self.s+dt.timedelta(minutes=n)
    def obs(self,d=0,clock=1):
        return dict(reported=self.shift(d),earliest=self.shift(clock),received=self.shift(clock+0.1),digest='test')
    def test_strict_gap(self):
        self.assertEqual(label(self.s,self.shift(5)),0)
        self.assertEqual(label(self.s,self.shift(4)),1)
        self.assertEqual(label(self.s,self.shift(-1)),1)
    def test_missing_and_cancellation(self):
        self.assertEqual(judge(self.s,None,[]),'no_reported_time')
        self.assertEqual(judge(self.s,self.obs(),['cancellation']),'cancellation')
    def test_clocks(self):
        self.assertEqual(judge(self.s,self.obs(-2,-1),[]),'awaiting_post_event_report')
        self.assertEqual(judge(self.s,self.obs(2,1),[]),'awaiting_post_event_report')
        self.assertEqual(judge(self.s,self.obs(2,2),[]),'eligible')
    def test_delay_bounds(self):
        for d in (-10,180):self.assertEqual(judge(self.s,self.obs(d,181),[]),'eligible')
        for d in (-11,181):self.assertEqual(judge(self.s,self.obs(d,182),[]),'delay_out_of_range')
    def test_same_id_other_site(self):
        ar,dp=('A','1','ar'),('A','2','dp')
        p={('A','1','2'):dict(arrival_event_id='1',departure_event_id='2',planned_cancellation='0',cutoff_utc=self.shift(-15).isoformat())}
        dates={ar:self.s,dp:self.shift(5)}
        obs={ar:self.obs(),('B','2','dp'):self.obs(5,6)}
        self.assertIsNone(resolve(p,dates,obs,{},Counter())[0]['actual_proxy_label'])
        obs[dp]=self.obs(5,6)
        self.assertEqual(resolve(p,dates,obs,{},Counter())[0]['actual_proxy_label'],0)
        obs[ar]=self.obs(2,6)
        self.assertEqual(resolve(p,dates,obs,{},Counter())[0]['actual_proxy_label'],1)
        self.assertIsNone(resolve(p,dates,obs,{ar:{'cancellation'}},Counter())[0]['actual_proxy_label'])
    def test_metrics(self):
        cases=[dict(eva='A',arrival_event_id=i,departure_event_id=i,state='eligible',actual_proxy_label=t,risk_score=s,predicted_positive=int(s>=.5),scheduled_transfer_minutes=d) for i,(t,s,d) in enumerate([(1,.8,6),(0,.3,11),(0,.7,7),(1,.1,10)])]
        self.assertIsNone(metrics([])['tn'])
        self.assertIsNone(metrics(cases[:1])['roc_auc'])
        m=metrics(cases)
        self.assertEqual([m[k] for k in ('tp','tn','fp','fn')],[1,1,1,1])
        self.assertEqual([m[k] for k in ('precision','recall','f1','roc_auc')],[.5]*4)
        self.assertAlmostEqual(m['average_precision'],.75)
if __name__=='__main__':unittest.main()

