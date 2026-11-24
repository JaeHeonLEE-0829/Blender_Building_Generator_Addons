"""Scene connection references, deterministic plans and safe endpoint constraints."""
from copy import deepcopy
import unittest
from building_creator.generators.environment import hillside,EnvironmentGenerator
from building_creator.core.environment import EnvironmentDocument
from building_creator.core.city import CityDocument
from building_creator.core.roads import promote
from building_creator.core.values import new_id
from building_creator.application.commands.village import group_existing,capture,merge
from building_creator.application.commands.ground import copy_surface,link_village
from building_creator.application.commands.road_connections import propose,HISTORY


def specimen(*,external=False):
    env=hillside(size=32);gid=next(iter(env.data['grounds']))
    def flat(d):
        d['grounds'][gid].update(slope=[0,0],amplitude=0);d['vegetation'][gid]['density']=0
        for r in d['roads'].values():
            for p in r['points']:p[2]=.06
    env=env.edited(flat);env,city,a=group_existing(env,CityDocument(),'A',pivot=[0,0,0]);region=next(iter(env.data['regions']));ra=next(iter(env.data['roads']))
    env=env.edited(lambda d:(d.update(version='1.7.0'),promote(d['roads'][ra],ra,region)));preset=capture(env,city,a,{})
    mesh={'vertices':[[-30,-40,0],[120,-40,0],[120,40,0],[-30,40,0],[32,-8,.003]],'faces':[[0,1,4],[1,2,4],[2,3,4],[3,0,4]],'triangles':[[0,1,4],[1,2,4],[2,3,4],[3,0,4]],'face_materials':[0]*4}
    from building_creator.core.ground_surface import definition
    env,city,target=copy_surface(env,city,mesh,[])
    if external:
        copied=env.data['grounds'][target]
        reference={k:deepcopy(copied[k]) for k in ('bounds','owner_id','frame_id','extensions')}
        reference.update(kind='EXTERNAL',object_id=new_id('groundref'))
        env=env.edited(lambda d:d['grounds'].__setitem__(target,reference))
    evidence='a'*64 if external else definition(env,target)
    env,city=link_village(env,city,a,target,evidence)
    env,city,designs,b=merge(env,city,preset,[70,0,0],validate=False);env,city=link_village(env,city,b,target,evidence)
    rb=next(k for k,r in env.data['roads'].items() if r['owner_id']==b);reg=new_id('region');ground=env.data['grounds'][target]
    env=env.edited(lambda d:d['regions'].__setitem__(reg,{'kind':'RESIDENTIAL','name':'Explicit scene corridor','bounds':[16,-30,54,10],'ground_id':target,'owner_id':env.building_id,'frame_id':ground['frame_id'],'extensions':{'future':{'keep':[1,2]}}}))
    return env,city,reg,ra,env.data['roads'][ra]['point_ids'][-1],rb,env.data['roads'][rb]['point_ids'][0]


class InterVillageRoadTests(unittest.TestCase):
    def test_scene_road_mesh_on_external_ground_replays_without_changing_source(self):
        env,city,*ends=specimen(external=True)
        target=env.data['regions'][ends[0]]['ground_id']
        q=propose(env,city,*ends)
        self.assertFalse(q['blocked'],q['report'])
        after=q['environment']
        self.assertEqual(env.data['grounds'][target],after.data['grounds'][target])
        rid=q['report']['road_id']
        planner=EnvironmentGenerator()
        baseline=planner.generate(env)
        joined=planner.generate(after)
        self.assertEqual(joined,EnvironmentGenerator().generate(EnvironmentDocument.loads(after.dumps())))
        entries={e.component['semantic']:e for e in joined.components}
        road=entries['road:'+rid]
        self.assertEqual(after.building_id,road.component['owner_id'])
        self.assertEqual(after.data['grounds'][target]['frame_id'],road.component['frame_id'])
        self.assertEqual('ENV_MESH',road.geometry_value('kind'))
        self.assertTrue(road.geometry_value('faces'))
        self.assertEqual([road.component_id],sorted(set(joined.by_id)-set(baseline.by_id)))
        external=entries['external:'+target]
        self.assertIsNone(external.geometry_value('vertices'))
        self.assertEqual(baseline.by_id[external.component_id].payload,external.payload)
        detached=propose(after,city,'',rid,'',remove=True)
        self.assertFalse(detached['blocked'],detached['report'])
        clean=planner.generate(detached['environment'])
        self.assertEqual({k:v.payload['geometry'] for k,v in baseline.by_id.items()},
                         {k:v.payload['geometry'] for k,v in clean.by_id.items()})

    def test_explicit_archived_connection_restores_ids_and_unknown_values(self):
        args=specimen();joined=propose(*args)['environment'];cid=next(iter(joined.data['connections']));rid=joined.data['connections'][cid]['road_id']
        joined=joined.edited(lambda d:(d['connections'][cid]['extensions'].update(future={'keep':[1,2]}),d['roads'][rid]['extensions'].update(future={'keep':3})))
        removed=propose(joined,args[1],'',rid,'',remove=True);self.assertFalse(removed['blocked'],removed['report']);before=removed['environment'].dumps()
        restored=propose(removed['environment'],args[1],'','','',restore_id=cid)
        self.assertFalse(restored['blocked'],restored['report']);self.assertEqual(before,removed['environment'].dumps())
        self.assertEqual(joined.data['connections'][cid],restored['environment'].data['connections'][cid]);self.assertEqual(joined.data['roads'][rid],restored['environment'].data['roads'][rid])
        self.assertEqual(removed['environment'].data['extensions'][HISTORY],restored['environment'].data['extensions'][HISTORY])
        again=propose(restored['environment'],args[1],'',rid,'',remove=True);self.assertFalse(again['blocked'],again['report'])
        with self.assertRaisesRegex(ValueError,'이미 사용'):propose(restored['environment'],args[1],'','','',restore_id=cid)
        changed=removed['environment'].edited(lambda d:d['roads'][args[3]]['points'][-1].__setitem__(2,.061))
        blocked=propose(changed,args[1],'','','',restore_id=cid);self.assertTrue(blocked['blocked']);self.assertEqual(changed.dumps(),blocked['environment'].dumps())
        corrupt=removed['environment'].edited(lambda d:d['extensions'][HISTORY]['retired'][cid].update(future='keep'))
        with self.assertRaisesRegex(ValueError,'보관 기록'):propose(corrupt,args[1],'','','',restore_id=cid)

    def test_restore_ui_without_explicit_archive_never_falls_back_to_new_join(self):
        from building_creator.application.services.road_proposal import compute
        args=specimen();env,city,region,ra,pa,rb,pb=args
        values={'road_action':'RESTORE','road_region_id':region,'road_selection_id':ra,'road_point_id':pa,'road_connect_target_id':rb,'road_connect_point_id':pb}
        for selection in (None,'','NONE'):
            values['road_retired_connection_id']=selection
            with self.assertRaisesRegex(ValueError,'명시적으로'):compute(env,city,values)
        self.assertFalse(env.data['connections'])

    def test_explicit_connection_keeps_authority_and_opens_only_two_caps(self):
        args=specimen();env,city=args[:2];raw=env.dumps();old=EnvironmentGenerator().generate(env);q=propose(*args)
        self.assertFalse(q['blocked'],q['report']);after=q['environment'];self.assertEqual('1.29.0',after.data['version']);self.assertEqual(raw,env.dumps());self.assertEqual(city.dumps(),q['city'].dumps())
        for rid,r in env.data['roads'].items():self.assertEqual(r,after.data['roads'][rid])
        plan=EnvironmentGenerator().generate(after);self.assertEqual(plan,EnvironmentGenerator().generate(EnvironmentDocument.loads(after.dumps())))
        changed=[]
        for cid,e in old.by_id.items():
            new=plan.by_id[cid]
            if e.payload['geometry']!=new.payload['geometry']:
                if e.geometry_value('kind')=='ENV_GROUND_LINK':
                    self.assertEqual({k:v for k,v in e.payload['geometry'].items() if k!='surface_evidence'},{k:v for k,v in new.payload['geometry'].items() if k!='surface_evidence'});continue
                changed.append(e.component['semantic']);self.assertEqual(len(e.geometry_value('faces'))-1,len(new.geometry_value('faces')))
                self.assertEqual(e.geometry_value('vertices'),new.geometry_value('vertices'))
        self.assertEqual({'road:'+args[3],'road:'+args[5]},set(changed))
        self.assertEqual(1,len(after.data['connections']));self.assertEqual(1,len(set(plan.by_id)-set(old.by_id)))

    def test_disconnect_restores_original_geometry_and_preserves_unknown_history(self):
        args=specimen();q=propose(*args);self.assertFalse(q['blocked']);env=q['environment'];rid=q['report']['road_id'];cid=q['report']['connection_id']
        d=env.to_dict();d['connections'][cid]['future']={'keep':[1,2]};d['connections'][cid]['endpoint_binding'][0]['future']='keep';d['connections'][cid]['endpoint_binding'][0]['frame']['future']='keep';env=EnvironmentDocument(d)
        removed=propose(env,args[1],'',rid,'',remove=True);self.assertFalse(removed['blocked'],removed['report']);after=removed['environment']
        self.assertNotIn(rid,after.data['roads']);self.assertNotIn(cid,after.data['connections']);self.assertEqual({'keep':[1,2]},after.data['extensions'][HISTORY]['retired'][cid]['connection']['future'])
        old,new=EnvironmentGenerator().generate(args[0]),EnvironmentGenerator().generate(after)
        self.assertEqual({k:v.payload['geometry'] for k,v in old.by_id.items()},{k:v.payload['geometry'] for k,v in new.by_id.items()})

    def test_duplicate_and_stale_endpoint_changes_are_blocked_without_retargeting(self):
        args=specimen();q=propose(*args);joined=q['environment'];again=propose(joined,*args[1:]);self.assertTrue(again['blocked']);self.assertTrue(any('사용' in r for r in again['report']['reasons']))
        for mutate in (lambda d:d['roads'][args[3]]['points'][-1].__setitem__(2,.0600001),lambda d:d['roads'][args[3]].update(width=6.1)):
            with self.assertRaisesRegex(ValueError,'참조가 바뀌'):joined.edited(mutate)

    def test_wrong_ends_alignment_width_owner_and_lock_are_explicit(self):
        args=specimen();q=propose(*args[:4],args[0].data['roads'][args[3]]['point_ids'][0],*args[5:]);self.assertTrue(q['blocked'])
        env=args[0].edited(lambda d:d['roads'][args[5]].update(width=7));q=propose(env,*args[1:]);self.assertTrue(q['blocked']);self.assertTrue(any('폭' in r for r in q['report']['reasons']))
        env=args[0].edited(lambda d:d['roads'][args[3]].update(locked=True))
        with self.assertRaisesRegex(ValueError,args[3]):propose(env,*args[1:])
        q=propose(*args[:5],args[3],args[4]);self.assertTrue(q['blocked'])

    def test_external_usage_blocks_disconnect_and_unknown_future_is_read_only(self):
        args=specimen();q=propose(*args);env=q['environment'];cid=q['report']['connection_id'];rid=q['report']['road_id']
        d=env.to_dict()
        # Region metadata is retained; direct use by an authored site blocks removal.
        d['sites']=deepcopy(d['sites']);sid=new_id('site');g=d['grounds'][d['roads'][rid]['ground_id']]
        d['sites'][sid]={'ground_id':d['roads'][rid]['ground_id'],'owner_id':env.building_id,'frame_id':g['frame_id'],'polygon':[[18,2],[20,2],[20,4],[18,4]],'height':0,'margin':0,'extensions':{'future_reference':rid}}
        with self.assertRaisesRegex(ValueError,sid):propose(EnvironmentDocument(d),args[1],'',rid,'',remove=True)
        future=env.to_dict();future['connections'][cid]['road_connection_version']='2.0.0';doc=EnvironmentDocument(future);self.assertTrue(doc.read_only);self.assertEqual(future,doc.to_dict())

    def test_reversed_rotated_frame_and_asymmetric_lane_profile(self):
        import math
        from building_creator.core.road_lanes import edit
        args=list(specimen());env,city,region,ra,pa,rb,pb=args;frame=env.data['roads'][rb]['frame_id']
        def change(d):
            d['version']='1.22.0'
            d['frames'][frame].update(origin=[70,-16,0],yaw=math.pi)
            edit(d['roads'][ra],3,2,'RIGHT');edit(d['roads'][rb],3,1,'RIGHT')
            d['roads'][ra]['extensions']['org.buildingcreator.road_lanes']['future']={'keep':True}
        env=env.edited(change);pb=env.data['roads'][rb]['point_ids'][-1]
        q=propose(env,city,region,ra,pa,rb,pb);self.assertFalse(q['blocked'],q['report'])
        self.assertEqual(env.data['roads'][ra],q['environment'].data['roads'][ra]);self.assertEqual(env.data['frames'],q['environment'].data['frames'])
        self.assertEqual(EnvironmentGenerator().generate(q['environment']),EnvironmentGenerator().generate(q['environment']))

    def test_existing_region_unknown_reference_blocks_disconnect(self):
        args=specimen();q=propose(*args);rid=q['report']['road_id'];joined=q['environment'].edited(lambda d:d['regions'][args[2]]['extensions'].update(future_road=rid))
        with self.assertRaisesRegex(ValueError,args[2]):propose(joined,args[1],'',rid,'',remove=True)

    def test_village_lifecycle_reports_connection_id_before_ground_restrictions(self):
        from building_creator.application.commands.village import transform
        args=specimen();q=propose(*args);joined=q['environment'];cid=q['report']['connection_id'];owner=joined.data['roads'][args[3]]['owner_id']
        with self.assertRaisesRegex(ValueError,cid):transform(joined,owner,[1,0,0],0)

