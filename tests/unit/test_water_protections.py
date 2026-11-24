"""Regressions from real water-authoring counterexamples, without bpy."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import unittest

from test_water_surface import supported_fixture,soil
from building_creator.application.commands.water_network import node,edge
from building_creator.core.city import CityDocument
from building_creator.core.environment import EnvironmentDocument,polygon_distance
from building_creator.core.ground_surface import definition,mesh_height,polygon_area
from building_creator.core.values import new_id
from building_creator.core.water_surface import layout
from building_creator.generators.environment import EnvironmentGenerator


def town():return CityDocument().edited(lambda d:d.update(version='1.2.0'))


def control():
    env,ids=supported_fixture();eid=next(eid for eid,e in env.data['water_edges'].items() if e['source_id']==ids['A'])
    q=edge(env,town(),'ADD_POINT',edge_id=eid,index=0,position=[-7.5,6,4.5]);assert not q['blocked'],q['report']
    return q['environment'],ids,eid,q['report']['affected_point_ids'][0]


class WaterProtectionTests(unittest.TestCase):
    def test_partial_two_upstreams_cover_node_and_conform_soil_with_unequal_widths(self):
        env,ids=supported_fixture();d=env.to_dict();d['water_edges']={eid:e for eid,e in d['water_edges'].items() if e['target_id']==ids['JOIN']}
        first=next(iter(d['water_edges'].values()));first.update(width=1.8,depth=1.25);partial=EnvironmentDocument(d);before=partial.dumps()
        hub=layout(d)['water-node:'+ids['JOIN']];centre=d['water_nodes'][ids['JOIN']]['position']
        self.assertLess(polygon_distance(*centre[:2],hub['outline']),0)
        self.assertLess(polygon_distance(*centre[:2],[v[:2] for v in hub['water_vertices']]),0)
        plan=EnvironmentGenerator().generate(partial);terrain=soil(plan)
        self.assertAlmostEqual(centre[2]-1.25-.02,mesh_height(terrain,*centre[:2]),places=6)
        self.assertAlmostEqual(64**2,sum(polygon_area([terrain['vertices'][i] for i in f]) for f in terrain['triangles']),places=6)
        d['water_edges']=dict(reversed(list(d['water_edges'].items())));self.assertEqual(plan.hash,EnvironmentGenerator().generate(EnvironmentDocument(d)).hash);self.assertEqual(before,partial.dumps())

    def test_point_delete_checks_root_and_same_edge_unknown_references(self):
        env,ids,eid,pid=control()
        for where in ('root','edge','city'):
            d=env.to_dict();city=town()
            if where=='root':d['extensions']['future_water_reference']={'point':pid}
            elif where=='edge':d['water_edges'][eid]['future_data']={'attached_to':pid}
            else:city=city.edited(lambda x:x['extensions'].update(future={'point':pid}))
            source=EnvironmentDocument(d);raw=source.dumps()
            with self.assertRaisesRegex(ValueError,'참조'):edge(source,city,'DELETE_POINT',edge_id=eid,index=0)
            self.assertEqual(raw,source.dumps())

    def test_locks_are_explicit_preserve_geometry_and_cannot_bypass_other_protections(self):
        env,ids,eid,pid=control();rid=next(iter(env.data['regions']));plan=EnvironmentGenerator().generate(env)
        for operation in ('point','edge','node'):
            q=node(env,town(),rid,'LOCK',node_id=ids['A']) if operation=='node' else edge(env,town(),'LOCK_POINT' if operation=='point' else 'LOCK',edge_id=eid,index=0)
            self.assertFalse(q['blocked'],q['report']);locked=q['environment'];locked_plan=EnvironmentGenerator().generate(locked)
            self.assertEqual({k:v.hash for k,v in plan.by_id.items()},{k:v.hash for k,v in locked_plan.by_id.items()});self.assertEqual([],q['report']['terrain_changes'])
            with self.assertRaisesRegex(ValueError,'잠[금긴]'):edge(locked,town(),'MOVE_POINT',edge_id=eid,index=0,position=[-7,6,4.5])
            if operation=='point':
                with self.assertRaisesRegex(ValueError,'잠[금긴]'):edge(locked,town(),'REMOVE',edge_id=eid)
            unlocked=node(locked,town(),rid,'UNLOCK',node_id=ids['A']) if operation=='node' else edge(locked,town(),'UNLOCK_POINT' if operation=='point' else 'UNLOCK',edge_id=eid,index=0)
            self.assertFalse(unlocked['blocked'],unlocked['report']);self.assertFalse(edge(unlocked['environment'],town(),'MOVE_POINT',edge_id=eid,index=0,position=[-7,6,4.5])['blocked'])
            protected=locked.edited(lambda x:x['regions'][rid].update(locked=True))
            with self.assertRaisesRegex(ValueError,'잠금'):
                if operation=='node':node(protected,town(),rid,'UNLOCK',node_id=ids['A'])
                else:edge(protected,town(),'UNLOCK_POINT' if operation=='point' else 'UNLOCK',edge_id=eid,index=0)

    def test_point_locks_version_previous_reader_and_independent_import(self):
        from building_creator.application.commands.village import capture,merge,transform
        env,ids,eid,pid=control();d=env.to_dict()
        for category in ('water_nodes','water_edges'):
            for v in d[category].values():v['water_version']='1.0.0';v.pop('point_locks',None)
        old=EnvironmentDocument(d);self.assertEqual(d,old.to_dict());locked=edge(old,town(),'LOCK_POINT',edge_id=eid,index=0)['environment']
        self.assertEqual('1.1.0',locked.data['water_edges'][eid]['water_version']);self.assertEqual(d['water_nodes'],locked.to_dict()['water_nodes'])
        archive=Path(__file__).resolve().parents[2]/'dist/building_creator-0.8.219.zip'
        code="import sys;sys.path.insert(0,sys.argv[1]);from building_creator.core.environment import EnvironmentDocument;s=sys.stdin.read();d=EnvironmentDocument.loads(s);assert d.read_only and d.dumps()==s"
        result=subprocess.run([sys.executable,'-c',code,str(archive)],input=locked.dumps(),text=True,encoding='utf8',capture_output=True);self.assertEqual(0,result.returncode,result.stderr)
        opaque=deepcopy(d);opaque['water_edges'][eid]['point_locks']={pid:True};opaque=EnvironmentDocument(opaque);self.assertTrue(opaque.read_only)
        vid=next(iter(d['villages']));preset=capture(locked,town(),vid,{})
        first,c,_,va=merge(EnvironmentDocument(),CityDocument(),preset,[100,0,0]);both,c,_,vb=merge(first,c,preset,[200,0,0]);locks=[v['point_locks'] for v in both.data['water_edges'].values() if v.get('point_locks')]
        self.assertEqual(2,len(locks));self.assertTrue(all(list(v.values())==[True] and pid not in v for v in locks));self.assertEqual(2,len({p for v in locks for p in v}))
        with self.assertRaisesRegex(ValueError,'잠긴 수계 제어점'):transform(both,va,[110,0,0],0)

    def test_water_ground_key_tracks_carving_but_not_flow_or_locks_and_old_no_water_key(self):
        env,ids=supported_fixture();gid=next(iter(env.data['grounds']));base=definition(env,gid);d=env.to_dict();eid=next(iter(d['water_edges']))
        d['water_edges'][eid].update(flow_speed=2.,locked=True);self.assertEqual(base,definition(EnvironmentDocument(d),gid))
        d['water_edges'][eid]['depth']=1.25;self.assertNotEqual(base,definition(EnvironmentDocument(d),gid))
        d=env.to_dict();d['water_edges'].clear();d['water_nodes'].clear();empty=EnvironmentDocument(d);self.assertNotEqual(base,definition(empty,gid))
        archive=Path(__file__).resolve().parents[2]/'dist/building_creator-0.8.219.zip'
        code="import sys;sys.path.insert(0,sys.argv[1]);from building_creator.core.environment import EnvironmentDocument;from building_creator.core.ground_surface import definition;print(definition(EnvironmentDocument.loads(sys.stdin.read()),sys.argv[2]))"
        result=subprocess.run([sys.executable,'-c',code,str(archive),gid],input=empty.dumps(),text=True,encoding='utf8',capture_output=True);self.assertEqual(0,result.returncode,result.stderr);self.assertEqual(definition(empty,gid),result.stdout.strip())

    def test_existing_ground_links_are_not_silently_reshaped_by_water(self):
        env,ids=supported_fixture();d=env.to_dict();gid=next(iter(d['grounds']));alias=new_id('gnd');d['grounds'][alias]={**deepcopy(d['grounds'][gid]),'kind':'LINK','target_ground_id':gid,'surface_evidence':definition(env,gid)}
        with self.assertRaisesRegex(ValueError,'기존 지면 연결.*'+alias):EnvironmentDocument(d)
        d['water_nodes'].clear();d['water_edges'].clear();self.assertFalse(EnvironmentDocument(d).read_only)


if __name__=='__main__':unittest.main()
