"""Separate native scene: fractional pad upgrade and exact atomic recovery."""
from threading import Event
from unittest.mock import patch
from test_ground_modes import GroundModesIntegrationTests,inventory
from building_creator.generators.environment import hillside
from building_creator.application.commands.environment import connect_placement
from building_creator.application.commands.village import group_existing
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter,facts
from building_creator.blender.adapters.city import load_city
from building_creator.blender.ground_runtime import conform_proposal
from building_creator.blender.ground_sources import surface
from building_creator.core.city import CityDocument,placement,footprint
from building_creator.core.frames import point
from building_creator.profiles.authoring import create_blueprint


class ProtectedTerrainNative(GroundModesIntegrationTests):
    def prepare_scene(self):
        env=hillside(size=32,road=False);gid=next(iter(env.data['grounds']));city=CityDocument()
        # Fixture preparation explicitly reserves the occupied strip. Plants
        # elsewhere remain at their existing exact native positions/variants.
        env=env.edited(lambda d:d['vegetation'][gid].update(exclusions=[[[-16,-8],[16,-8],[16,8],[-16,8]]]))
        bp=create_blueprint('HOUSE',parameters={'building.floor_count':1,'facade.bays':1,'vegetation.count':0,'site.width':6,'site.depth':5})
        for x,y in ((-8.17,.73),(8.17,-.73)):
            p=placement(bp.building_id,(x,y,0))
            city=city.edited(lambda d,p=p:(d['designs'].__setitem__(bp.building_id,{'design_id':bp.building_id,'name':'Fractional shared house'}),d['placements'].__setitem__(p['placement_id'],p)))
            env,city=connect_placement(env,city,p['placement_id'],footprint(bp.parameters),gid,margin=1)
        env,city,owner=group_existing(env,city,'Fractional occupied pads',pivot=[0,0,0])
        self.publish({'environment':env,'city':city},blueprints={bp.building_id:bp})
        obj=next(o for o in self.scene.objects if o.get('bc_environment_component') and o.name.startswith('terrain:'))
        self.scene.bc_environment.ground=obj;self.gid=gid
        return env,city,obj

    def test_fractional_upgrade_preserves_houses_scatter_and_native_contact(self):
        env,city,obj=self.prepare_scene();old=load_environment_plan(self.scene)
        old_sample=surface(self.scene,env,self.gid,plan=old)[0]
        errors=[abs(old_sample(*q)-s['height']) for s in env.data['sites'].values() for q in old_sample.contact_points(s['polygon'])]
        self.assertGreater(max(errors),.011)
        keep={o.as_pointer():(o.data.as_pointer() if o.data else None,facts(o)) for o in self.scene.objects if o.get('bc_environment_component') and not o.name.startswith('terrain:')}
        proposal=conform_proposal(self.scene,obj);self.publish(proposal)
        desired=load_environment(self.scene);sample=surface(self.scene,desired,self.gid,plan=load_environment_plan(self.scene))[0]
        for s in desired.data['sites'].values():
            frame=desired.data['frames'][s['frame_id']];poly=[point(frame,p) for p in s['polygon']]
            for x,y in sample.contact_points(poly):self.assertLessEqual(abs(sample(x,y)-s['height']-frame['origin'][2]),.001)
        self.assertEqual(city.dumps(),load_city(self.scene).dumps());self.assertEqual(env.data['vegetation'],desired.data['vegetation'])
        for o in self.scene.objects:
            if o.as_pointer() in keep:self.assertEqual(keep[o.as_pointer()],(o.data.as_pointer() if o.data else None,facts(o)))
        self.assertEqual(set(old.by_id),set(load_environment_plan(self.scene).by_id))

    def test_cancel_stage_failures_and_persist_failure_restore_exact_resources(self):
        env,city,obj=self.prepare_scene();q=conform_proposal(self.scene,obj);raw=self.state();ids=inventory()
        for stage in ('BEFORE','PRECOMMIT'):
            def fault(at):
                if at==stage:raise RuntimeError('Injected '+stage)
            with self.assertRaises(RuntimeError):self.publish(q,fault=fault)
            self.assertEqual(raw,self.state());self.assertEqual(ids,inventory())
        stop=Event();original=EnvironmentAdapter.apply
        def apply(adapter,change,context):
            result=original(adapter,change,context);stop.set();return result
        with patch.object(EnvironmentAdapter,'apply',apply),self.assertRaises(Exception):self.publish(q,cancelled=stop.is_set)
        self.assertTrue(stop.is_set());self.assertEqual(raw,self.state());self.assertEqual(ids,inventory())
        original=EnvironmentAdapter.persist
        def persist(adapter,*args):original(adapter,*args);raise RuntimeError('Injected persist')
        with patch.object(EnvironmentAdapter,'persist',persist),self.assertRaises(RuntimeError):self.publish(q)
        self.assertEqual(raw,self.state());self.assertEqual(ids,inventory())

    def test_native_lock_and_post_preview_direct_edit_block(self):
        env,city,obj=self.prepare_scene();raw=self.state();ids=inventory();obj['bc_locked']=True
        with self.assertRaisesRegex(ValueError,'잠금'):conform_proposal(self.scene,obj)
        obj['bc_locked']=False;q=conform_proposal(self.scene,obj);obj.data.vertices[0].co.z+=.001
        with self.assertRaisesRegex(ValueError,'직접|수정|달라'):self.publish(q)
        self.assertEqual(raw,self.state());self.assertEqual(ids,inventory())

    def test_previous_odd_edge_access_transition_remains_blocked(self):
        from intervillage_occupied_fixture import source_village
        env,city,owner,blueprints,preset=source_village(depth=5,centers=(-15,15))
        self.publish({'environment':env,'city':city},blueprints=blueprints)
        gid=next(iter(env.data['grounds']));old=load_environment_plan(self.scene)
        cid=next(e.component_id for e in old.components if e.component['semantic'].startswith('terrain:'+gid+':'))
        obj=next(o for o in self.scene.objects if o.get('bc_environment_component')==cid);self.scene.bc_environment.ground=obj
        sample=surface(self.scene,env,gid,plan=old)[0]
        self.assertGreater(max(abs(sample(*q)-s['height']) for s in env.data['sites'].values() for q in sample.contact_points(s['polygon'])),.011)
        raw=self.state();ids=inventory()
        with self.assertRaisesRegex(ValueError,'진입로의 보호 접지'):conform_proposal(self.scene,obj)
        self.assertEqual(raw,self.state());self.assertEqual(ids,inventory())

    def test_silent_native_coordinate_error_is_detected_and_rolled_back(self):
        env,city,obj=self.prepare_scene();q=conform_proposal(self.scene,obj);raw=self.state();ids=inventory()
        original=EnvironmentAdapter.apply
        def apply(adapter,change,context):
            result=original(adapter,change,context)
            cid=(change.after or change.before).component_id
            matches=[o for o in adapter.objects(env.building_id) if o.get('bc_environment_component')==cid]
            if matches and matches[0].type=='MESH':matches[0].data.vertices[0].co.z+=.00001
            return result
        with patch.object(EnvironmentAdapter,'apply',apply),self.assertRaisesRegex(Exception,'좌표|계획|결과'):
            self.publish(q)
        self.assertEqual(raw,self.state());self.assertEqual(ids,inventory())

