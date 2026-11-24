"""Bridge foundation work-in-progress, not UI or integrated gate evidence."""
from copy import deepcopy
import math
import unittest
from test_water_surface import supported_fixture
from building_creator.core.environment import EnvironmentDocument
from building_creator.core.values import new_id,digest
from building_creator.core.bridges import validate,shape,VERSION
from building_creator.generators.bridges import reset_foundations,verify_support,geometry,SupportSurface


def fixture():
    env,ids=supported_fixture();d=env.to_dict();eid=next(k for k,e in d['water_edges'].items() if e['source_id']==ids['BOTTOM']);d['water_edges'][eid]['width']=8.;env=EnvironmentDocument(d);d=env.to_dict();scope={k:d['water_edges'][eid][k] for k in ('ground_id','region_id','owner_id','frame_id')}
    b={'bridge_version':VERSION,'bridge_id':new_id('brdg'),**scope,'kind':'PEDESTRIAN','points':[[17,-20,7],[17,20,7]],'point_ids':[new_id('brpt'),new_id('brpt')],
       'width':2.,'sidewalk':0.,'deck_thickness':.4,'deck_height':7.6,'approach_length':8.,'pier_spacing':6.,'pier_size':.5,'rail_height':1.1,'water_clearance':.5,'wave_allowance':.2,'channel_clearance':2.,'foundation_embed':.75,'water_ids':[eid],'road_endpoints':[],'road_binding':[],'extensions':{'future':{'keep':[1,False,'x']}}}
    b=reset_foundations(d,b);d['bridges']={b['bridge_id']:b};return d,b,eid


def road_fixture():
    from building_creator.application.commands.bridges import propose,PARAMETERS
    from building_creator.core.roads import promote
    from building_creator.core.city import CityDocument
    d,b,eid=fixture();d.pop('bridges');refs=[]
    for points,index in (([[15,-30,7],[15,-20,7]],1),([[15,20,7],[15,30,7]],0)):
        rid=new_id('road');r={k:b[k] for k in ('owner_id','frame_id','ground_id','region_id')};r.update(points=points,width=6.,sidewalk=1.,blend=3.,extensions={});promote(r,rid,b['region_id']);d['roads'][rid]=r;refs.append({'road_id':rid,'point_id':r['point_ids'][index]})
    parameters={k:b[k] for k in PARAMETERS};parameters.update(width=6.,sidewalk=1.)
    q=propose(EnvironmentDocument(d),CityDocument().edited(lambda x:x.update(version='1.2.0')),b['region_id'],'CREATE',kind='ROAD',road_endpoints=refs,water_ids=[eid],**parameters)
    assert not q['blocked'],q['report'];return q['environment'].to_dict(),q['environment'].to_dict()['bridges'][q['report']['bridge_id']],eid


class BridgeFoundationTests(unittest.TestCase):
    def test_actual_underwater_piers_bed_embed_and_real_asset_geometry(self):
        d,b,eid=fixture();before=deepcopy(d);validate(d);spec=verify_support(d,b);self.assertEqual(24.,spec['span']);self.assertEqual(4,len(spec['piers']));self.assertTrue(any(b['foundations'][p['part_id']]['bottom']<1 for p in spec['piers']))
        parts=geometry(d,b);self.assertEqual(set(spec['part_ids']),{p['part_id'] for p in parts});self.assertEqual(9,len(parts));self.assertTrue(all(p['geometry']['bridge_asset_contracts'] for p in parts));self.assertEqual(before,d)
        for p in parts:
            g=p['geometry'];self.assertEqual(len(g['faces']),len(g['face_materials']));self.assertTrue(all(all(math.isfinite(v) for v in point) for point in g['vertices']))
        self.assertEqual(digest(parts),digest(geometry(d,b)))

    def test_deeper_bed_does_not_silently_move_foundations(self):
        d,b,eid=fixture();saved=deepcopy(b);d['water_edges'][eid]['depth']=2.5
        with self.assertRaisesRegex(ValueError,'기초가 노출'):verify_support(d,b)
        self.assertEqual(saved,b);reset=reset_foundations(d,b);self.assertEqual(saved['bridge_id'],reset['bridge_id']);self.assertEqual(saved['point_ids'],reset['point_ids']);self.assertEqual(set(saved['foundations']),set(reset['foundations']));self.assertEqual(saved['extensions'],reset['extensions']);verify_support(d,reset)

    def test_underdeck_wave_channel_and_scope_constraints_are_explicit(self):
        d,b,eid=fixture()
        for mutate,reason in ((lambda x:x.update(water_clearance=10),'상판 하부'),(lambda x:x.update(channel_clearance=7),'수로 유지'),(lambda x:x['points'][0].__setitem__(0,100),'범위'),(lambda x:x.update(water_ids=['wedge_missing']),'수계 참조')):
            candidate=deepcopy(d);mutate(candidate['bridges'][b['bridge_id']])
            # Moving a landing invalidates foundations first; scope still must
            # fail without any silent adjustment or mutation of the source.
            with self.assertRaises(ValueError):validate(candidate)
        self.assertEqual([[17,-20,7],[17,20,7]],b['points'])

    def test_protected_parcel_and_foundation_locks_are_not_overwritten(self):
        d,b,eid=fixture();pid=new_id('parcel');scope={k:b[k] for k in ('ground_id','region_id','owner_id','frame_id')};d['parcels'][pid]={**scope,'polygon':[[16,-9],[18,-9],[18,-7],[16,-7]]}
        with self.assertRaisesRegex(ValueError,'보호 대상.*'+pid):validate(d)
        d['parcels'].clear();part=next(iter(b['foundations']));b['foundations'][part]['locked']=True
        with self.assertRaisesRegex(ValueError,'보호된 교각'):reset_foundations(d,b)

    def test_document_command_and_plan_reuse_old_soil_and_water(self):
        from building_creator.application.commands.bridges import propose,PARAMETERS
        from building_creator.core.city import CityDocument
        from building_creator.generators.environment import EnvironmentGenerator
        d,b,eid=fixture();d.pop('bridges');source=EnvironmentDocument(d);city=CityDocument().edited(lambda x:x.update(version='1.2.0'));raw=source.dumps();generator=EnvironmentGenerator();old=generator.generate(source)
        q=propose(source,city,b['region_id'],'CREATE',kind='PEDESTRIAN',points=b['points'],water_ids=[eid],**{k:b[k] for k in PARAMETERS});self.assertFalse(q['blocked'],q['report']);env=q['environment'];self.assertEqual('1.38.0',env.data['version']);self.assertFalse(env.read_only);self.assertEqual(raw,source.dumps());plan=generator.generate(env)
        self.assertEqual(9,generator.metrics['bridge_generated']);self.assertEqual(0,generator.metrics['terrain_generated']);self.assertEqual(0,generator.metrics['shared_buildings_compiled']);self.assertTrue(all(plan.by_id[k].hash==v.hash for k,v in old.by_id.items()))
        bid=q['report']['bridge_id'];before=deepcopy(env.data['bridges'][bid]);changed=propose(env,city,b['region_id'],'EDIT',bridge_id=bid,deck_height=7.7);self.assertFalse(changed['blocked'],changed['report']);self.assertEqual(before['point_ids'],changed['environment'].data['bridges'][bid]['point_ids']);self.assertEqual(before['foundations'],changed['environment'].data['bridges'][bid]['foundations'])
        locked=propose(env,city,b['region_id'],'LOCK',bridge_id=bid);self.assertFalse(locked['blocked']);self.assertEqual(plan.hash,generator.generate(locked['environment']).hash)
        blocked=propose(locked['environment'],city,b['region_id'],'EDIT',bridge_id=bid,width=3.);self.assertTrue(blocked['blocked']);self.assertIn('잠금',str(blocked['report']['reasons']))

    def test_vegetation_is_blocked_and_older_reader_preserves_new_schema(self):
        from pathlib import Path
        import sys,subprocess
        from building_creator.generators.environment import EnvironmentGenerator
        d,b,eid=fixture();d['version']='1.38.0';env=EnvironmentDocument(d);raw=env.dumps()
        archive=Path(__file__).resolve().parents[2]/'dist/building_creator-0.8.220.zip';code="import sys;sys.path.insert(0,sys.argv[1]);from building_creator.core.environment import EnvironmentDocument;s=sys.stdin.read();d=EnvironmentDocument.loads(s);assert d.read_only and d.dumps()==s"
        run=subprocess.run([sys.executable,'-c',code,str(archive)],input=raw,text=True,encoding='utf8',capture_output=True);self.assertEqual(0,run.returncode,run.stderr)
        d['vegetation'][b['ground_id']]={'owner_id':b['owner_id'],'frame_id':b['frame_id'],'frozen_points':{'GRASS':[[17,-10,7,1,0]]},'density':0,'seed':42,'exclusions':[]}
        with self.assertRaisesRegex(ValueError,'교량·진입.*식생'):EnvironmentGenerator().generate(EnvironmentDocument(d))

    def test_road_bridge_reuses_explicit_endpoints_and_opens_only_bound_end_caps(self):
        from building_creator.application.commands.bridges import propose,PARAMETERS
        from building_creator.core.bridges import project_roads
        from building_creator.core.roads import promote
        from building_creator.core.city import CityDocument
        from building_creator.generators.environment import EnvironmentGenerator
        d,b,eid=fixture();d.pop('bridges');refs=[]
        for points,index in (([[15,-30,7],[15,-20,7]],1),([[15,20,7],[15,30,7]],0)):
            rid=new_id('road');r={k:b[k] for k in ('owner_id','frame_id','ground_id','region_id')};r.update(points=points,width=6.,sidewalk=1.,blend=3.,extensions={});promote(r,rid,b['region_id']);d['roads'][rid]=r;refs.append({'road_id':rid,'point_id':r['point_ids'][index]})
        env=EnvironmentDocument(d);city=CityDocument().edited(lambda x:x.update(version='1.2.0'));parameters={k:b[k] for k in PARAMETERS};parameters.update(width=6.,sidewalk=1.)
        q=propose(env,city,b['region_id'],'CREATE',kind='ROAD',road_endpoints=refs,water_ids=[eid],**parameters);self.assertFalse(q['blocked'],q['report']);desired=q['environment'];bid=q['report']['bridge_id'];record=desired.data['bridges'][bid];self.assertEqual([[15,-20,7],[15,20,7]],record['points']);self.assertEqual(d['roads'],desired.to_dict()['roads'])
        projected=project_roads(desired.data,desired.data['roads']);self.assertEqual(['END'],projected[refs[0]['road_id']]['_open_ends']);self.assertEqual(['START'],projected[refs[1]['road_id']]['_open_ends'])
        plan=EnvironmentGenerator().generate(desired);deck=next(e for e in plan.components if e.geometry_value('bridge_role')=='DECK');self.assertTrue({'asphalt','sidewalk','curb','marking'}<=set(deck.geometry_value('materials')))
        source=desired.dumps();broken=desired.to_dict();broken['roads'][refs[0]['road_id']]['width']=7.
        with self.assertRaisesRegex(ValueError,'폭|참조'):EnvironmentDocument(broken)
        self.assertEqual(source,desired.dumps())

    def test_road_coedit_is_explicit_and_unknown_binding_data_survives(self):
        from building_creator.application.commands.bridges import propose
        from building_creator.core.city import CityDocument
        d,b,eid=road_fixture();bid=b['bridge_id'];d['bridges'][bid]['road_binding'][0]['future_payload']={'keep':[1,False]};d['bridges'][bid]['road_binding'][0]['frame']['future_frame']='retained';env=EnvironmentDocument(d);city=CityDocument().edited(lambda x:x.update(version='1.2.0'));raw=env.dumps()
        blocked=propose(env,city,b['region_id'],'EDIT',bridge_id=bid,width=6.5);self.assertTrue(blocked['blocked']);self.assertEqual(raw,blocked['environment'].dumps())
        q=propose(env,city,b['region_id'],'EDIT',bridge_id=bid,width=6.5,coedit_roads=True);self.assertFalse(q['blocked'],q['report']);desired=q['environment'];self.assertEqual(2,len(q['report']['changed_roads']));self.assertEqual(d['bridges'][bid]['road_binding'][0]['future_payload'],desired.data['bridges'][bid]['road_binding'][0]['future_payload']);self.assertEqual('retained',desired.data['bridges'][bid]['road_binding'][0]['frame']['future_frame']);self.assertEqual(raw,env.dumps())
        protected=deepcopy(d);rid=b['road_endpoints'][1]['road_id'];protected['roads'][rid]['locked']=True
        q=propose(EnvironmentDocument(protected),city,b['region_id'],'EDIT',bridge_id=bid,width=6.5,coedit_roads=True);self.assertTrue(q['blocked']);self.assertIn(rid,str(q['report']['reasons']))

    def test_abutment_overhang_beyond_deck_is_protected_too(self):
        d,b,eid=fixture();pid=new_id('parcel');scope={k:b[k] for k in ('ground_id','region_id','owner_id','frame_id')};d['parcels'][pid]={**scope,'polygon':[[18.05,-12.1],[18.15,-12.1],[18.15,-11.9],[18.05,-11.9]]}
        with self.assertRaisesRegex(ValueError,'기존 보호 대상.*'+pid):validate(d)

    def test_abutment_only_water_contact_requires_selection_and_channel_clearance(self):
        from building_creator.core.water_surface import layout as water_layout
        from building_creator.core.regions import overlap

        data,bridge,main_edge=fixture()
        bridge['channel_clearance']=.25
        source,outlet=new_id('wnod'),new_id('wnod')
        template=data['water_edges'][main_edge]
        scope={k:template[k] for k in ('water_version','region_id','ground_id','owner_id','frame_id')}
        # The deck's east edge is x=18. The first abutment ends at x=18.20.
        for nid,y,role in ((source,-15,'SOURCE'),(outlet,-9,'OUTLET')):
            data['water_nodes'][nid]={**scope,'position':[18.39,y,1.],'role':role,'extensions':{}}
        neighbor=new_id('wedge')
        data['water_edges'][neighbor]={**scope,'source_id':source,'target_id':outlet,'kind':'CHANNEL',
            'control_points':[],'point_ids':[],'width':.25,'depth':.25,'bank_width':.10,
            'wet_width':.02,'flow_speed':1.,'extensions':{}}
        profile=water_layout(data)['water-edge:'+neighbor]
        geometry=shape(bridge)
        abutment=geometry['abutments'][0]
        self.assertEqual(overlap(geometry['footprint'],profile['outline']),0)
        self.assertGreater(overlap(abutment['polygon'],profile['outline']),1e-8)
        original=deepcopy(data)
        with self.assertRaisesRegex(ValueError,'선택하지 않은 수계.*'+abutment['part_id']+'.*'+neighbor):
            validate(data)
        self.assertEqual(data,original)

        # Selection permits contact with its bank while the reserved channel stays clear.
        bridge['water_ids'].append(neighbor)
        validate(data)
        # A 7.5cm shift makes the reserved corridor overlap the abutment by 1cm.
        for nid in (source,outlet):data['water_nodes'][nid]['position'][0]=18.315
        with self.assertRaisesRegex(ValueError,'교대가 지정 수로 유지 공간.*'+abutment['part_id']+'.*'+neighbor):
            validate(data)
        # Moving the bank beyond the overhang restores the original selection.
        for nid in (source,outlet):data['water_nodes'][nid]['position'][0]=18.50
        bridge['water_ids'].remove(neighbor)
        validate(data)

        # The public water editor must also preserve the bridge on a bank widening.
        from building_creator.application.commands.water_network import edge
        from building_creator.core.bridges import ENVIRONMENT_VERSION
        from building_creator.core.city import CityDocument
        data['version']=ENVIRONMENT_VERSION
        environment=EnvironmentDocument(data)
        city=CityDocument().edited(lambda d:d.update(version='1.2.0'))
        before=environment.dumps()
        result=edge(environment,city,'EDIT',edge_id=neighbor,wet_width=.12)
        self.assertTrue(result['blocked'],result['report'])
        self.assertIn(abutment['part_id'],str(result['report']['reasons']))
        self.assertIn(neighbor,str(result['report']['reasons']))
        self.assertEqual(result['environment'].dumps(),before)
        self.assertIs(result['city'],city)

    def test_projected_seams_reject_blocked_caps_and_changed_actual_profile(self):
        from building_creator.core.bridges import project_roads
        from building_creator.generators.bridges import verify_plan_seams
        from building_creator.generators.environment import road_mesh
        d,b,eid=road_fixture();parts=geometry(d,b);roads={rid:road_mesh(r) for rid,r in project_roads(d,d['roads']).items()};verify_plan_seams(b,parts,roads);rid=b['road_endpoints'][0]['road_id']
        closed=deepcopy(roads);closed[rid]=road_mesh(d['roads'][rid])
        with self.assertRaisesRegex(ValueError,'막힌 중복'):verify_plan_seams(b,parts,closed)
        changed=deepcopy(roads)
        for vertex in changed[rid]['vertices']:
            if vertex[1]==-20 and vertex[2]>=7:vertex[2]+=.03
        with self.assertRaisesRegex(ValueError,'기존 도로 투영'):verify_plan_seams(b,parts,changed)

    def test_early_blocked_preview_retains_attempted_geometry_scope_and_source(self):
        from building_creator.application.commands.bridges import propose
        from building_creator.core.city import CityDocument
        from building_creator.generators.environment import EnvironmentGenerator
        d,b,eid=road_fixture();env=EnvironmentDocument(d);city=CityDocument().edited(lambda x:x.update(version='1.2.0'));raw=env.dumps();plan=EnvironmentGenerator().generate(env)
        q=propose(env,city,b['region_id'],'EDIT',bridge_id=b['bridge_id'],width=6.5)
        self.assertTrue(q['blocked']);r=q['report'];self.assertEqual(6.5,r['after']['width']);self.assertEqual(b['point_ids'],r['after']['point_ids']);self.assertEqual(set(shape(b)['part_ids']),set(r['affected_part_ids']));self.assertEqual({v['road_id'] for v in b['road_endpoints']},set(r['affected_road_ids']));self.assertNotEqual(r['before_bounds'],r['after_bounds']);self.assertEqual(2,len(r['road_width_requests']));self.assertFalse(r['changed_roads']);self.assertEqual(raw,q['environment'].dumps());self.assertEqual(plan.hash,EnvironmentGenerator().generate(q['environment']).hash)
        locked=deepcopy(d);locked['bridges'][b['bridge_id']]['locked']=True;protected=EnvironmentDocument(locked)
        q=propose(protected,city,b['region_id'],'EDIT',bridge_id=b['bridge_id'],deck_height=7.7)
        self.assertTrue(q['blocked']);self.assertIn('잠금',str(q['report']['reasons']));self.assertEqual(7.7,q['report']['after']['deck_height']);self.assertEqual(b['foundations'],q['report']['after']['foundations']);self.assertEqual(9,len(q['report']['affected_part_ids']));self.assertEqual(protected.dumps(),q['environment'].dumps());self.assertEqual(raw,env.dumps())

    def test_invalid_requested_geometry_keeps_original_preview_and_authority(self):
        from building_creator.application.commands.bridges import propose
        from building_creator.core.city import CityDocument
        d,b,eid=fixture();d['version']='1.38.0';env=EnvironmentDocument(d);city=CityDocument().edited(lambda x:x.update(version='1.2.0'));raw=env.dumps()
        for value in (float('nan'),0.,100.):
            q=propose(env,city,b['region_id'],'EDIT',bridge_id=b['bridge_id'],pier_spacing=value)
            self.assertTrue(q['blocked']);self.assertIsNone(q['report']['after_bounds']);self.assertEqual(set(shape(b)['part_ids']),set(q['report']['affected_part_ids']));self.assertEqual(raw,q['environment'].dumps())


if __name__=='__main__':unittest.main()
