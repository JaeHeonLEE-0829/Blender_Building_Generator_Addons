"""Fresh call-local projection preserves full independent/shared collision checks."""
from pathlib import Path
from copy import deepcopy
import math,runpy,unittest
from unittest.mock import patch
from test_fences import fixture,create
from test_shared_fences import fixture as shared_fixture,create as shared_create
from building_creator.core.fences import collisions,layout
from building_creator.core.frames import point,validate as validate_frame
from building_creator.core.values import canonical_json

legacy=runpy.run_path(str(Path(__file__).resolve().parents[1]/'fixtures/fence_collision_050.py'))['collisions']

def outcome(call,d,f,parts):
    before=canonical_json(d)
    try:call(d,f,parts);result=None
    except ValueError as exc:result=str(exc)
    assert before==canonical_json(d),'Collision observation mutated authority'
    return result

def base():
    e,c,p,s=fixture();q=create(e,c,p,s);assert not q['blocked'],q['report']
    d=q['environment'].to_dict();f=d['fences'][q['report']['fence_id']]
    return d,f,layout(d,f)

def plant(d,f,kind,xy,scale=1,*,rotated=False):
    frame=deepcopy(d['frames'][f['frame_id']]);fid=f['frame_id']
    if rotated:
        frame.update(origin=[37.125,-12.375,2.125],yaw=.371);fid='projection-test-frame';d['frames'][fid]=frame
    world=point(d['frames'][f['frame_id']],[*xy,0]);local=point(frame,world,inverse=True)
    d['vegetation']={'observed-plants':{'frame_id':fid,'frozen_points':{kind:[[*local,scale,.25,2,'protected-plant']]}}}

class FenceCollisionProjectionTests(unittest.TestCase):
    def equivalent(self,d,f,parts):
        expected=outcome(legacy,d,f,parts);self.assertEqual(expected,outcome(collisions,d,f,parts));return expected

    def test_real_independent_and_shared_layout_preserve_all_guards(self):
        d,f,parts=base();self.assertIsNone(self.equivalent(d,f,parts))
        e,c,ids=shared_fixture();q=shared_create(e,c,ids);self.assertFalse(q['blocked'],q['report'])
        d=q['environment'].to_dict();f=d['fences'][q['report']['fence_id']];parts=layout(d,f)
        self.assertIsNone(self.equivalent(d,f,parts))
        xy=[(parts[0]['a'][i]+parts[0]['b'][i])/2 for i in (0,1)]
        plant(d,f,'SHRUB',xy,rotated=True);self.assertIn('protected-plant',self.equivalent(d,f,parts))

    def test_multi_frame_radius_and_boundary_cases_match_original_order(self):
        original,f,parts=base();v=next(p for p in parts if p['role']=='PANEL');center=[sum(p[i] for p in v['footprint'])/4 for i in (0,1)]
        for kind,scale in [('TREE',1),('SHRUB',.25),('GRASS',2),('ROCK',.5)]:
            for dx,dy in [(0,0),(.101,0),(0,.101),(-4.375,1.125),(15.125,-24.5)]:
                with self.subTest(kind=kind,scale=scale,delta=(dx,dy)):
                    d=deepcopy(original);plant(d,f,kind,[center[0]+dx,center[1]+dy],scale,rotated=True)
                    self.equivalent(d,f,parts)

    def test_actual_changed_plant_frame_scale_pad_and_access_are_fresh(self):
        d,f,parts=base();v=next(p for p in parts if p['role']=='PANEL');center=[sum(p[i] for p in v['footprint'])/4 for i in (0,1)]
        plant(d,f,'TREE',[-28,-28],.1,rotated=True);self.assertIsNone(self.equivalent(d,f,parts))
        settings=next(iter(d['vegetation'].values()));row=settings['frozen_points']['TREE'][0]
        row[:3]=point(d['frames'][settings['frame_id']],point(d['frames'][f['frame_id']],[*center,0]),inverse=True)
        self.assertIn('protected-plant',self.equivalent(d,f,parts))
        row[:3]=[-28,-28,0];row[3]=10;self.equivalent(d,f,parts)
        d['frames'][settings['frame_id']]['origin'][0]+=3.125;self.equivalent(d,f,parts)
        d['vegetation']={};sid=next(iter(d['sites']));d['sites'][sid]['polygon']=deepcopy(v['footprint'])
        self.assertIn(sid,self.equivalent(d,f,parts))
        d['sites'][sid]['polygon']=[[-1,-1],[1,-1],[1,1],[-1,1]]
        d['sites'][sid]['access']=[v['a'],v['b']]
        self.assertIn(sid,self.equivalent(d,f,parts))

    def test_native_frame_work_reduced_without_omitting_any_plant(self):
        d,f,parts=base();plant(d,f,'GRASS',[-28,-28],.1,rotated=True)
        rows=next(iter(d['vegetation'].values()))['frozen_points']['GRASS'];rows.extend([r[:] for r in rows]*79)
        for i,row in enumerate(rows):row[6]='far-plant-'+str(i)
        with patch('building_creator.core.frames.validate',wraps=validate_frame) as calls:
            old=outcome(legacy,d,f,parts);old_count=calls.call_count
        with patch('building_creator.core.frames.validate',wraps=validate_frame) as calls:
            new=outcome(collisions,d,f,parts);new_count=calls.call_count
        self.assertIsNone(old);self.assertEqual(old,new);self.assertLess(new_count,old_count/5)
        self.assertGreaterEqual(new_count,2,'Both cross-frame projections are validated once per frame')

    def test_empty_parts_no_spurious_reads(self):
        d,f,_=base();d['vegetation']={'future':{}}
        self.assertIsNone(self.equivalent(d,f,[]))

    def test_disjoint_broad_phase_keeps_concave_checks_and_reduces_clipping(self):
        import building_creator.core.fences as module
        d,f,parts=base();site=deepcopy(next(iter(d['sites'].values())))
        site['polygon']=[[-28,-28],[-24,-28],[-24,-24],[-25,-24],[-25,-27],[-27,-27],[-27,-24],[-28,-24]]
        site['access']=[];d['sites']['explicit-remote-pad']=site
        original=module.overlap
        with patch.dict(legacy.__globals__,overlap=unittest.mock.Mock(wraps=original)):
            expected=outcome(legacy,d,f,parts);old_count=legacy.__globals__['overlap'].call_count
        with patch.object(module,'overlap',wraps=original) as calls:
            self.assertEqual(expected,outcome(module.collisions,d,f,parts));new_count=calls.call_count
        self.assertLess(new_count,old_count/2)
