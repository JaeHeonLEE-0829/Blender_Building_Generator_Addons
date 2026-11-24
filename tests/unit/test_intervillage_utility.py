"""Scene-owned wire connections over one explicitly shared actual ground."""
from copy import deepcopy
from pathlib import Path
import json
import math
import subprocess
import sys
import unittest

from test_utility_connections import fixture
from building_creator.application.commands.ground import copy_surface,link_village
from building_creator.application.commands.utility_connections import propose
from building_creator.application.commands.village import capture,merge,remove,transform
from building_creator.core.environment import EnvironmentDocument
from building_creator.core.frames import point
from building_creator.core.utility_connections import create,layout
from building_creator.generators.environment import EnvironmentGenerator


def two_villages(rotated=False,stations=(90,6)):
    env,city,_=fixture(stations=stations);owner=next(iter(env.data['villages']))
    preset=capture(env,city,owner,{})
    mesh={'vertices':[[100,-180,0],[450,-180,0],[450,180,0],[100,180,0]],
          'faces':[[0,1,2,3]],'triangles':[[0,1,2],[0,2,3]],
          'face_materials':[0],'extensions':{'future':{'keep':42}}}
    env,city,target=copy_surface(env,city,mesh,[])
    villages=[]
    for origin,yaw in [([200,0,0],0),([330,30,0],math.pi/6) if rotated else ([335,0,0],0)]:
        env,city,_,vid=merge(env,city,preset,origin,yaw=yaw,validate=False)
        env,city=link_village(env,city,vid,target,'explicit-test-surface')
        villages.append(vid)
    poles=[[v for v in env.data['facilities'].values() if v['owner_id']==vid and v['asset_kind']=='POLE_KR'] for vid in villages]
    source=max(poles[0],key=lambda p:p['position'][0])['facility_id']
    target_pole=min(poles[1],key=lambda p:p['position'][0])['facility_id']
    return env,city,villages,target,source,target_pole


class InterVillageUtilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.env,cls.city,cls.villages,cls.ground,cls.source,cls.target=two_villages()

    def test_explicit_retire_restore_keeps_wire_ids_unknowns_and_neighbours(self):
        from building_creator.application.commands.utility_connections import HISTORY
        q=propose(self.env,self.city,'CREATE',source_id=self.source,target_id=self.target,allow_cross_village=True)
        self.assertFalse(q['blocked'],q['report']);sid=q['report']['span_id'];e=q['environment']
        e=e.edited(lambda d:d['utility_spans'][sid]['extensions'].update(future={'keep':[1,2]}));saved=deepcopy(e.data['utility_spans'][sid]);raw=e.dumps()
        retired=propose(e,self.city,'RETIRE',span_id=sid);self.assertFalse(retired['blocked'],retired['report']);empty=retired['environment']
        self.assertEqual(raw,e.dumps());self.assertNotIn(sid,empty.data['utility_spans']);self.assertEqual(saved,empty.data['extensions'][HISTORY]['retired'][sid])
        restored=propose(empty,self.city,'RESTORE',span_id=sid);self.assertFalse(restored['blocked'],restored['report']);self.assertEqual(saved,restored['environment'].data['utility_spans'][sid])
        for key in ('villages','frames','grounds','roads','regions','facilities','sites','vegetation'):self.assertEqual(e.data[key],restored['environment'].data[key])
        self.assertTrue(propose(restored['environment'],self.city,'RESTORE',span_id=sid)['blocked'])
        target_frame=empty.data['facilities'][self.target]['frame_id']
        changed=empty.edited(lambda d:d['frames'][target_frame]['origin'].__setitem__(0,d['frames'][target_frame]['origin'][0]+.1))
        rejected=propose(changed,self.city,'RESTORE',span_id=sid);self.assertTrue(rejected['blocked']);self.assertEqual(changed.dumps(),rejected['environment'].dumps())
        locked=empty.edited(lambda d:d['facilities'][self.source].update(locked=True))
        self.assertTrue(propose(locked,self.city,'RESTORE',span_id=sid)['blocked'])
        self.assertTrue(propose(empty,self.city,'RESTORE',span_id='')['blocked'])
        referenced=e.edited(lambda d:d['extensions'].update(future_reference={'wire':next(iter(saved['channels'].values()))['wire_id']}))
        self.assertTrue(propose(referenced,self.city,'RETIRE',span_id=sid)['blocked'])
        modified=propose(restored['environment'],self.city,'EDIT',span_id=sid,sag=.8)
        self.assertFalse(modified['blocked'],modified['report']);again=propose(modified['environment'],self.city,'RETIRE',span_id=sid)
        self.assertTrue(again['blocked']);self.assertEqual(modified['environment'].dumps(),again['environment'].dumps())

    def test_cross_village_bundle_exact_recovery_keeps_original_wire(self):
        from building_creator.application.commands.village_cross_utility_bundle import capture as capture_cross
        from building_creator.application.commands.ground import copy_link_for_village_export
        from building_creator.application.commands.ground_resources import make
        from building_creator.application.commands.facilities import propose as facility
        from building_creator.application.commands.village_exact_recovery import prepare
        q=propose(self.env,self.city,'CREATE',source_id=self.source,target_id=self.target,allow_cross_village=True)
        e=q['environment'];vid=self.villages[0];sid=q['report']['span_id'];span=deepcopy(e.data['utility_spans'][sid])
        for fid,f in list(e.data['facilities'].items()):
            if f['owner_id']==vid and fid!=self.source:
                change=facility(e,self.city,f['region_id'],'REMOVE',facility_id=fid);self.assertFalse(change['blocked'],change['report']);e=change['environment']
        cross=capture_cross(e,vid);transport=e.edited(lambda d:d['utility_spans'].pop(sid))
        gid=next(k for k,g in transport.data['grounds'].items() if g.get('owner_id')==vid)
        mesh={'vertices':[[-100,-180,0],[250,-180,0],[250,180,0],[-100,180,0]],'faces':[[0,1,2,3]],'triangles':[[0,1,2],[0,2,3]],'face_materials':[0],'extensions':{}}
        transport=copy_link_for_village_export(transport,vid,gid,mesh,[],make([],{}))
        bundle=capture(transport,self.city,vid,{},include_connections=True,cross_snapshot=cross);self.assertEqual('1.7.0',bundle['version'])
        removed,town,_=remove(e,self.city,vid,True,remove_internal_utility=True,disconnect_cross_utility=True,retain_utility=True)
        before=(removed.dumps(),town.dumps());restored=prepare(removed,town,bundle,restore_link=True,restore_cross=True)
        self.assertEqual(before,(removed.dumps(),town.dumps()));self.assertEqual(span,restored['environment'].data['utility_spans'][sid]);self.assertEqual([sid],restored['restored_cross_ids'])
        self.assertEqual(e.data['facilities'][self.target],restored['environment'].data['facilities'][self.target])
        with self.assertRaisesRegex(ValueError,'독립 가져오기'):merge(removed,town,bundle,[0,0,0])
        altered=removed.edited(lambda d:d['facilities'][self.target].update(locked=True))
        with self.assertRaises(ValueError):prepare(altered,town,bundle,restore_link=True,restore_cross=True)
        with self.assertRaises(ValueError):prepare(removed,town,bundle,restore_cross=True)

    def test_explicit_cross_village_link_preserves_existing_authority_and_projects_ports(self):
        e,c=self.env,self.city;raw=e.dumps();city=c.dumps()
        blocked=propose(e,c,'CREATE',source_id=self.source,target_id=self.target)
        self.assertTrue(blocked['blocked']);self.assertEqual(raw,blocked['environment'].dumps())
        self.assertIn(self.villages[0],str(blocked['report']['reasons']))
        q=propose(e,c,'CREATE',source_id=self.source,target_id=self.target,allow_cross_village=True)
        self.assertFalse(q['blocked'],q['report']);after=q['environment'];span=q['report']['after'];sid=span['span_id']
        self.assertEqual('1.1.0',span['utility_span_version']);self.assertEqual('INTER_VILLAGE',span['connection_kind']);self.assertEqual('SCENE',span['scope'])
        self.assertEqual(set(self.villages),{r['owner_id'] for r in q['report']['references']})
        self.assertEqual(raw,e.dumps());self.assertEqual(city,c.dumps());self.assertEqual(city,q['city'].dumps())
        for key in ('villages','frames','grounds','roads','regions','facilities','sites','vegetation'):
            self.assertEqual(e.data[key],after.data[key])
        for curve,port in zip(layout(after.data,span),span['endpoint_binding'][1]['ports']):
            expected=point(span['endpoint_binding'][1]['frame'],port['position'])
            actual=point(curve['frame'],curve['points'][-1])
            for a,b in zip(actual,expected):self.assertAlmostEqual(a,b,places=10)
            self.assertEqual(33,len(curve['points']))
        old_plan=EnvironmentGenerator().generate(e);plan=EnvironmentGenerator().generate(after)
        for cid,entry in old_plan.by_id.items():self.assertEqual(entry.payload['geometry'],plan.by_id[cid].payload['geometry'])
        self.assertEqual(4,len([p for p in plan.components if p.component['semantic'].startswith('wire:')]))
        self.assertEqual(after.dumps(),EnvironmentDocument.loads(after.dumps()).dumps())
        edit=propose(after,c,'EDIT',span_id=sid,sag=.8)
        self.assertFalse(edit['blocked'],edit['report']);self.assertEqual(q['report']['wire_ids'],edit['report']['wire_ids'])
        duplicate=propose(after,c,'CREATE',source_id=self.target,target_id=self.source,allow_cross_village=True)
        self.assertTrue(duplicate['blocked']);self.assertIn(sid,str(duplicate['report']['reasons']))
        for vid in self.villages:
            for operation in (lambda vid=vid:transform(after,vid,[0,0,0],0),lambda vid=vid:remove(after,c,vid),lambda vid=vid:capture(after,c,vid,{},include_connections=True)):
                with self.assertRaisesRegex(ValueError,sid):operation()
        self.assertEqual(city,c.dumps())

    def test_old_reader_is_read_only_and_invalid_ownership_ground_or_locks_block(self):
        e,c=self.env,self.city;before=e.dumps()
        q=propose(e,c,'CREATE',source_id=self.source,target_id=self.target,allow_cross_village=True)
        self.assertFalse(q['blocked'],q['report']);doc=q['environment'];raw=doc.dumps()
        old_zip=Path(__file__).resolve().parents[2]/'dist/building_creator-0.8.68.zip'
        code="import sys;sys.path.insert(0,sys.argv[1]);from building_creator.core.environment import EnvironmentDocument;s=sys.stdin.read();d=EnvironmentDocument.loads(s);assert d.read_only and d.dumps()==s;print('read_only_raw_exact')"
        old=subprocess.run([sys.executable,'-c',code,str(old_zip)],input=raw,capture_output=True,text=True,encoding='utf8')
        self.assertEqual(0,old.returncode,old.stderr);self.assertIn('read_only_raw_exact',old.stdout)
        future=doc.to_dict();future['utility_spans'][q['report']['span_id']]['connection_kind']='FUTURE_PROVIDER'
        self.assertTrue(EnvironmentDocument(future).read_only);self.assertEqual(future,EnvironmentDocument(future).to_dict())
        for fid in (self.source,self.target):
            changed=e.edited(lambda d:d['facilities'][fid].update(locked=True))
            rejected=propose(changed,c,'CREATE',source_id=self.source,target_id=self.target,allow_cross_village=True)
            self.assertTrue(rejected['blocked']);self.assertIn(fid,str(rejected['report']['reasons']))
            self.assertEqual(changed.dumps(),rejected['environment'].dumps())
        bad=e.to_dict();bad['grounds'][bad['facilities'][self.target]['ground_id']]['target_ground_id']=next(k for k,v in bad['grounds'].items() if v['owner_id'] in bad['villages'] and v['kind']=='TERRAIN')
        with self.assertRaisesRegex(ValueError,'지면'):create(bad,self.source,self.target,allow_cross_village=True)
        with self.assertRaisesRegex(ValueError,'참/거짓'):create(e.data,self.source,self.target,allow_cross_village='yes')
        same_owner=[v['facility_id'] for v in e.data['facilities'].values() if v['owner_id']==self.villages[0]]
        rejected=propose(e,c,'CREATE',source_id=same_owner[0],target_id=same_owner[1],allow_cross_village=True)
        self.assertTrue(rejected['blocked']);self.assertIn(self.villages[0],str(rejected['report']['reasons']))
        self.assertEqual(before,rejected['environment'].dumps())
        changed=deepcopy(doc.data);changed['frames'][changed['facilities'][self.target]['frame_id']]['origin'][0]+=.01
        with self.assertRaisesRegex(ValueError,'달라졌습니다'):layout(changed,changed['utility_spans'][q['report']['span_id']])
        self.assertEqual(before,e.dumps())

    def test_rotated_second_village_uses_world_ports_without_rewriting_frames(self):
        e,c,villages,_,source,target=two_villages(rotated=True);before=e.dumps()
        q=propose(e,c,'CREATE',source_id=source,target_id=target,allow_cross_village=True)
        self.assertFalse(q['blocked'],q['report']);span=q['report']['after']
        self.assertNotEqual(span['endpoint_binding'][0]['frame']['yaw'],span['endpoint_binding'][1]['frame']['yaw'])
        self.assertEqual(before,e.dumps());self.assertEqual(e.data['frames'],q['environment'].data['frames'])
        for curve,port in zip(layout(q['environment'].data,span),span['endpoint_binding'][1]['ports']):
            expected=point(span['endpoint_binding'][1]['frame'],port['position'])
            actual=point(curve['frame'],curve['points'][-1])
            for a,b in zip(actual,expected):self.assertAlmostEqual(a,b,places=10)

    def test_rotated_cross_village_span_and_local_span_share_exact_authored_terminal(self):
        e,c,owners,_,source,target=two_villages(stations=(90,6,40))
        angle=.2;co,si=math.cos(angle),math.sin(angle)
        def rotate(d):
            for frame in d['frames'].values():
                if frame['owner_id'] in owners:
                    x,y,z=frame['origin'];frame['origin']=[co*x-si*y,si*x+co*y,z];frame['yaw']=angle
        e=e.edited(rotate);raw=e.dumps()
        cross=propose(e,c,'CREATE',source_id=source,target_id=target,allow_cross_village=True)
        self.assertFalse(cross['blocked'],cross['report'])
        third=next(k for k,v in e.data['facilities'].items() if v['owner_id']==owners[1] and v.get('surface_binding',{}).get('station')==40)
        local=propose(cross['environment'],c,'CREATE',source_id=target,target_id=third)
        self.assertFalse(local['blocked'],local['report'])
        before=layout(local['environment'].data,cross['report']['after'])
        after=layout(local['environment'].data,local['report']['after'])
        for a,b in zip(before,after):
            self.assertEqual(a['joint_positions']['target'],b['joint_positions']['source'])
            self.assertEqual(a['target_facility_id'],b['source_facility_id'])
            self.assertEqual(a['target_port_id'],b['source_port_id'])
        self.assertEqual(raw,e.dumps())
        self.assertEqual(8,len([p for p in EnvironmentGenerator().generate(local['environment']).components if p.component['semantic'].startswith('wire:')]))
        from building_creator.core.utility_connections import validate_world_curves
        curves=[]
        for span in local['environment'].data['utility_spans'].values():
            for curve in layout(local['environment'].data,span):
                curve['span_id']=span['span_id'];curve['points']=[point(curve['frame'],p) for p in curve['points']];curves.append(curve)
        validate_world_curves(curves)
        # Matching Asset port names on another facility are still not joints.
        bad=deepcopy(curves)
        for curve in bad:
            if curve['span_id']==local['report']['span_id']:curve['source_facility_id']=source
        with self.assertRaisesRegex(ValueError,'통과 여유'):validate_world_curves(bad)
