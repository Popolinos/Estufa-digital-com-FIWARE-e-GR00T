"""Offline unit tests: no GPU, no Docker, no data of real experiments."""
import json, tempfile, unittest
from pathlib import Path
from experiments.campaign import plan,EXPS,SHORT_EXPS
from experiments.analyze import derive,partition,wilson,paired,stats,sync_metrics,analyze,summaries
from experiments.live import LiveReport
from unified.science import PickJudge, identifiers

SETTINGS=json.loads((Path(__file__).parent/'settings.json').read_text())
def evt(event,sec,**kw):return dict(event=event,monotonic_ns=int(sec*1e9),**kw)

class ScienceTests(unittest.TestCase):
    def test_plan(self):
        from collections import Counter
        p=plan('formal',SETTINGS,EXPS)
        self.assertEqual(Counter(r['experiment'] for r in p),dict(E01=1,E02=10,E03=60,E04=30,E05=90,E06=90,E07=60,E08=36,E09=30))
        self.assertEqual(p,plan('formal',SETTINGS,EXPS))
        a={r['pair_id']:r for r in p if r['experiment']=='E05'}
        for r in p:
            if r['experiment'] in ('E06','E07'):
                self.assertEqual(r['seed'],a[r['pair_id']]['seed'])
                self.assertEqual(r['offset_xy'],a[r['pair_id']]['offset_xy'])
        self.assertEqual(len({identifiers(r,0) for r in p}),len(p))
    def test_short_plan(self):
        from collections import Counter
        short=dict(SETTINGS,**json.loads((Path(__file__).parent/'short_profile.json').read_text()))
        p=plan('short',short,SHORT_EXPS)
        self.assertEqual(Counter(r['experiment'] for r in p),dict(E03=6,E05=12,E08=8))
        self.assertEqual(Counter(r['condition'] for r in p if r['experiment']=='E03'),dict(normal=2,loss=2,disabled=2))
        self.assertEqual(Counter((r['fruit'],r['condition']) for r in p if r['experiment']=='E05'),
                         {(f,c):2 for f in ('apple','banana','eggplant') for c in ('fixed','shifted')})
        self.assertEqual(Counter(r['condition'] for r in p if r['experiment']=='E08'),dict(automatic=6,normal=1,disabled=1))
        self.assertEqual(p,plan('short',short,SHORT_EXPS))
    def test_partial_report_reads_only_committed_episodes(self):
        import csv
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);f=root/'partial-case';f.mkdir()
            cases=plan('partial-case',SETTINGS,['E03'],True)
            (f/'plan.json').write_text(json.dumps(cases))
            first=next(s for s in cases if s['condition']=='loss')
            td=root/first['trial_rel'];td.mkdir(parents=True)
            ev=[evt('trial_started',0),evt('observation_begin',1),evt('fault_applied',1.1),evt('alert_open',2,rule_id='packet_loss:dht001'),evt('observation_end',3),evt('trial_finished',4)]
            for e in ev:e.update(trial_id=first["trial_id"])
            (td/'events_sim.jsonl').write_text('\n'.join(json.dumps(x) for x in ev))
            report=LiveReport(f)
            self.assertEqual(report.update()[0]['pending'],3)
            (td/'status.json').write_text(json.dumps(dict(status='collected',returncode=0)))
            progress=report.update()[0]
            self.assertEqual((progress['collected'],progress['pending'],progress['successes']),(1,2,1))
            with (f/'partial'/'trials.csv').open() as file:r=list(csv.DictReader(file))
            self.assertEqual(sum(x['success']=='True' for x in r),1)
            self.assertTrue((f/'partial'/'index.html').is_file())
            self.assertTrue((f/'partial'/'E03_metrics.csv').is_file())
            second=next(s for s in cases if s['condition']=='normal')
            td2=root/second['trial_rel'];td2.mkdir(parents=True)
            (td2/'status.json').write_text(json.dumps(dict(status='incomplete',returncode=2)))
            self.assertEqual(report.update()[0]['incomplete'],1)
            analyze(f,completed_only=True)
            with (f/'analysis'/'trials.csv').open() as file:r=list(csv.DictReader(file))
            self.assertEqual(sum(x['eligible']=='True' for x in r),1)
    def test_detection_metrics(self):
        r=[dict(experiment='E03',condition=c,eligible=True,detected=v,success=(v if c=='loss' else not v)) for c,v in [('loss',True),('loss',False),('normal',True),('normal',False),('disabled',False)]]
        m={x['metric']:x for x in summaries(r)}
        self.assertEqual(m['precision']['rate'],.5);self.assertEqual(m['f1']['score'],.5)
        self.assertEqual(m['f1']['n'],4)
    def test_pilot(self):
        p=plan('pilot-x',SETTINGS,EXPS,True)
        self.assertTrue(all(r['pilot'] for r in p))
        self.assertEqual(len([r for r in p if r['experiment']=='E05']),6)
    def test_pick(self):
        j=PickJudge(1)
        self.assertFalse(j.update(1.06,True,0))
        self.assertFalse(j.update(1.07,True,.9))
        self.assertFalse(j.update(1.07,False,1))
        self.assertFalse(j.update(1.07,True,1.1))
        self.assertTrue(j.update(1.07,True,2.1))
        self.assertFalse(j.update(1.04,True,2.2))
    def test_overlap(self):
        c='a';ev=[evt('inference_begin',1,command_id=c,call_id=1),evt('motion_begin',2,command_id=c,kind='nav'),
            evt('inference_end',3,command_id=c,call_id=1),evt('motion_end',4,command_id=c,kind='nav')]
        result=partition(ev,c,0,int(5e9))
        self.assertEqual(result,dict(inference_only_s=1.,motion_only_s=1.,overlap_s=1.,remaining_s=2.))
        self.assertEqual(partition(ev[:-1],c,0,int(5e9)),{})
    def test_no_false_success(self):
        s=next(r for r in plan('formal',SETTINGS,EXPS) if r['experiment']=='E05')
        self.assertFalse(derive(s,[],{})['eligible'])
        ev=[evt('trial_started',0),evt('primary_command',1,command_id='a'),evt('command_published',1,command_id='a'),evt('mission_finished',2,command_id='a',outcome='success'),evt('task_verified',2,command_id='a')]
        self.assertFalse(derive(s,ev,{})['success'])
        ev.insert(-1,evt('pick_sample',1.9,command_id='a',success=True))
        self.assertTrue(derive(s,ev,{})['success'])
    def test_sync(self):
        ev=[evt('observation_begin',0),evt('sim_pose',0,pose=[0,0,0]),evt('robot_published',.01,run_id='r',seq=1,origin_ns=0,pose=[0,0,0]),
            evt('gateway_applied',.05,kind='robot_state',run_id='r',seq=1,pose=[0,0,0]),evt('sim_pose',.1,pose=[1,0,0]),evt('observation_end',.3)]
        data,_=sync_metrics(ev,'T');self.assertEqual(len(data),2);self.assertEqual(data[0]['position_error_m'],1);self.assertAlmostEqual(data[0]['age_s'],.1)
    def test_stats(self):
        self.assertIsNone(stats([])['p95']);self.assertAlmostEqual(wilson(0,10)[0],0)
        self.assertEqual(stats([1,2,3])['median'],2)
    def test_empty_campaign_no_fabrication(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/'x';f.mkdir()
            (f/'plan.json').write_text(json.dumps(plan('x',SETTINGS,['E05'],True)))
            analyze(f)
            t=(f/'analysis'/'trials.csv').read_text()
            self.assertIn('not_run',t);self.assertTrue((f/'analysis'/'metrics.csv').is_file())
    def test_analysis_with_fixture(self):
        # Synthetic fixture verifies plot and aggregation path; never persisted in deliverable.
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);f=root/'pilot-x';f.mkdir()
            s=next(r for r in plan('pilot-x',SETTINGS,['E05'],True))
            (f/'plan.json').write_text(json.dumps([s]));td=root/s['trial_rel'];td.mkdir(parents=True)
            c='cmd';ev=[evt('trial_started',0),evt('command_published',1,command_id=c),evt('primary_command',1,command_id=c),
                evt('command_received',1.1,command_id=c),evt('inference_begin',1.2,command_id=c,call_id=1),
                evt('inference_end',1.4,command_id=c,call_id=1),evt('motion_begin',1.4,command_id=c,kind='vla_action'),
                evt('motion_end',2,command_id=c,kind='vla_action'),evt('pick_sample',2,command_id=c,success=True),
                evt('task_verified',2,command_id=c),evt('mission_finished',2,command_id=c,outcome='success')]
            for e in ev:e.update(trial_id=s['trial_id'])
            (td/'events_sim.jsonl').write_text('\n'.join(json.dumps(x) for x in ev))
            analyze(f)
            self.assertTrue((f/'analysis'/'E05_sucesso.png').is_file())
            self.assertTrue((f/'analysis'/'E05_decomposicao.pdf').is_file())
            self.assertIn('inference_only_s',(f/'analysis'/'trials.csv').read_text())
if __name__=='__main__':unittest.main()
