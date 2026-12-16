"""Offline E10 tests, with temporary fixtures only; no simulated results delivered."""
import collections,copy,csv,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from experiments.campaign import plan,HORIZONS
from experiments.analyze import derive,analyze,paired
from experiments.horizon import rollup
from experiments.live import LiveReport
from unified import science

SETTINGS=json.loads((Path(__file__).parent/'settings.json').read_text())

def events(s,success=True):
    h=s['n_action_steps'];cid='fake-command';tid=s['trial_id']
    def e(name,t,**kw):
        return dict(event=name,monotonic_ns=round(t*1e9),trial_id=tid,experiment='E10',**kw)
    out=[e('initial_geometry',0,object_id='gr_banana_4_1',object_position=[1,2,3],base_pose=[1,2,0]),
         e('horizon_preflight',.1,n_action_steps=h),e('trial_started',.5),
         e('primary_command',1,command_id=cid),e('command_published',1,command_id=cid),
         e('command_received',1.001,command_id=cid),e('horizon_selected',1.1,command_id=cid,n_action_steps=h),
         e('horizon_validated',1.2,command_id=cid,n_action_steps=h),
         e('inference_begin',1.3,command_id=cid,call_id=1),e('inference_end',1.4,command_id=cid,call_id=1),
         e('horizon_batch',1.4,command_id=cid,call_id=1,n_action_steps=h,decoded_actions=h)]
    for i in range(h):
        tick=1.5+i*.2
        out += [e('motion_begin',tick,command_id=cid,kind='vla_action'),e('motion_end',tick+.1,command_id=cid,kind='vla_action'),
                e('horizon_action_executed',tick+.1,command_id=cid,call_id=1,action_index=i+1),
                e('pick_sample',tick+.1,command_id=cid,object_id='gr_banana_4_1',success=bool(success and i==h-1))]
    if success:out.append(e('task_verified',4,command_id=cid))
    out += [e('mission_finished',4 if success else 61,command_id=cid,outcome='success' if success else 'timeout'),e('trial_finished',62)]
    return out

class HorizonTests(unittest.TestCase):
    def test_plan_30_matched_triplets(self):
        p=plan('banana-horizonte',SETTINGS,['E10']);self.assertEqual(len(p),90)
        self.assertEqual(collections.Counter(r['n_action_steps'] for r in p),{1:30,3:30,8:30})
        self.assertEqual(collections.Counter((r['n_action_steps'],r['position']) for r in p),{(h,pos):15 for h in HORIZONS for pos in ('fixed','shifted')})
        self.assertEqual(p,plan('banana-horizonte',SETTINGS,['E10']))
        orders=collections.Counter()
        for i in range(0,len(p),3):
            group=p[i:i+3]
            self.assertEqual(len({r['pair_id'] for r in group}),1)
            self.assertEqual(len({r['seed'] for r in group}),1)
            self.assertEqual(len({tuple(r['offset_xy']) for r in group}),1)
            self.assertEqual({r['n_action_steps'] for r in group},set(HORIZONS))
            self.assertTrue(all(r['fruit']=='banana' and r['world']=='greenhouse-fruit' and r['target']=={'table':4,'row':1} for r in group))
            self.assertEqual([r['within_block_order'] for r in group],[0,1,2])
            orders[tuple(r['n_action_steps'] for r in group)]+=1
        self.assertEqual(sorted(orders.values()),[5]*6)
        self.assertEqual(len({r['trial_id'] for r in p}),90)
    def test_pilot_is_distinct(self):
        q=plan('pilot-e10',SETTINGS,['E10'],True);p=plan('e10',SETTINGS,['E10'])
        self.assertEqual(len(q),3);self.assertTrue(all(r['pilot'] for r in q))
        self.assertFalse({r['seed'] for r in q}&{r['seed'] for r in p})
    def test_both_config_overrides_only_e10(self):
        import yaml
        cfg=yaml.safe_load((Path(__file__).parent.parent/'config.yaml').read_text())
        orig=copy.deepcopy(cfg)
        for s in plan('pilot-e10',SETTINGS,['E10'],True):
            with patch.object(science,'spec',return_value=s):
                c=science.configure(copy.deepcopy(cfg))
                self.assertEqual(c['groot']['inference']['n_action_steps'],s['n_action_steps'])
                self.assertEqual(c['groot']['inference']['pick_n_action_steps'],s['n_action_steps'])
                self.assertEqual(c['groot']['inference']['max_actions'],cfg['groot']['inference']['max_actions'])
        with patch.object(science,'spec',return_value=None):self.assertEqual(science.configure(cfg),orig)
        with patch.object(science,'spec',return_value=plan('old',SETTINGS,['E05'],True)[0]):
            self.assertEqual(science.configure(copy.deepcopy(cfg))['groot']['inference'],orig['groot']['inference'])
    def test_decode_actual_horizons_and_reject_unsupported(self):
        import sys,numpy as np
        path=str(Path(__file__).parent.parent/'simulation'/'baseline')
        sys.path.insert(0,path)
        try:
            from robot.policy import decode,validate_config,STATE,KEYS
            mods={'video':{'modality_keys':['image'],'delta_indices':[0]},'state':{'modality_keys':STATE,'delta_indices':[0]},'action':{'modality_keys':KEYS,'delta_indices':list(range(8))}}
            a={'action.'+k:np.ones((1,8,1),np.float32) for k in KEYS}
            for h in HORIZONS:
                validate_config(mods,h)
                self.assertEqual(len(decode(a,h)),h)
            mods['action']['delta_indices']=list(range(3))
            with self.assertRaises(ValueError):validate_config(mods,8)
        finally:sys.path.remove(path)
    def test_verified_horizon_metrics(self):
        for s in plan('pilot-e10',SETTINGS,['E10'],True):
            r=derive(s,events(s),{})
            self.assertTrue(r['eligible']);self.assertTrue(r['success'])
            self.assertEqual(r['effective_n_action_steps'],s['n_action_steps'])
            self.assertEqual(r['actions_executed'],s['n_action_steps'])
            self.assertEqual(r['inference_calls'],1)
            self.assertAlmostEqual(r['inference_observed_s'],.1)
            self.assertEqual(r['response_s'],3)
            self.assertEqual(r['task_duration_s'],3)
            r=derive(s,events(s,False),{})
            self.assertTrue(r['eligible']);self.assertFalse(r['success'])
            self.assertEqual(r['task_duration_s'],60)
    def test_bad_horizon_and_target_are_not_failures(self):
        s=plan('pilot-e10',SETTINGS,['E10'],True)[0]
        for bad in ('horizon_validated','horizon_batch','initial_geometry'):
            ev=events(s)
            e=next(v for v in ev if v['event']==bad)
            if bad=='initial_geometry':e['object_id']='other'
            elif bad=='horizon_batch':e['decoded_actions']=99
            else:e['n_action_steps']=99
            r=derive(s,ev,{})
            self.assertFalse(r['eligible']);self.assertIsNone(r['success'])
        ev=[e for e in events(s) if e['event']!='mission_finished']
        self.assertFalse(derive(s,ev,{})['eligible'])
    def test_censored_inference(self):
        s=plan('pilot-e10',SETTINGS,['E10'],True)[0];ev=events(s,False)
        ev.append(dict(event='inference_begin',command_id='fake-command',call_id=2,monotonic_ns=60_000_000_000,trial_id=s['trial_id']))
        ev.sort(key=lambda v:v['monotonic_ns'])
        r=derive(s,ev,{})
        self.assertFalse(r['success']);self.assertTrue(r['eligible'])
        self.assertEqual(r['inference_calls_started'],2)
        self.assertEqual(r['inference_censored_calls'],1)
        self.assertAlmostEqual(r['inference_observed_s'],1.1)
    def test_partial_and_full_plots(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);folder=root/'pilot-e10';folder.mkdir()
            p=plan(folder.name,SETTINGS,['E10'],True);(folder/'plan.json').write_text(json.dumps(p))
            report=LiveReport(folder);report.update()
            with (folder/'partial'/'E10_resumo.csv').open() as f:initial=list(csv.DictReader(f))
            self.assertTrue(all(r['pending']=='1' and r['rate']=='' for r in initial))
            for index,s in enumerate(p):
                td=root/s['trial_rel'];td.mkdir(parents=True)
                (td/'events_sim.jsonl').write_text('\n'.join(json.dumps(e) for e in events(s,success=index!=1)))
                (td/'status.json').write_text(json.dumps(dict(status='collected',returncode=0)))
                report.update()
            analyze(folder,completed_only=True)
            with (folder/'analysis'/'E10_resumo.csv').open() as f:summary=list(csv.DictReader(f))
            self.assertEqual(sum(int(r['successes']) for r in summary),2)
            self.assertEqual(sum(int(r['eligible']) for r in summary),3)
            self.assertTrue((folder/'analysis'/'E10_sucesso.png').is_file())
            self.assertTrue((folder/'analysis'/'E10_acoes.pdf').is_file())
            with (folder/'analysis'/'trials.csv').open() as f:r=list(csv.DictReader(f))
            self.assertEqual(len(r),3)
            data=[derive(s,events(s,success=i!=1),{}) for i,s in enumerate(p)]
            self.assertEqual(len([r for r in paired(data) if r['metric']=='delta_success_pp']),3)
            self.assertEqual(len(rollup(data)),3)

if __name__=='__main__':unittest.main()
