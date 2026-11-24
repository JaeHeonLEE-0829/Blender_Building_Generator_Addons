"""Actual linked ground is copied without modifying its source."""
from test_ground_modes import GroundModesIntegrationTests,inventory,drain
from building_creator.blender.adapters.environment import load_environment
from building_creator.blender.adapters.city import load_city
from building_creator.blender.ground_runtime import link_proposal
from building_creator.blender.ground_sources import source_evidence
from building_creator.blender.village_linked_ground import capture as capture_ground
from building_creator.blender.adapters.execution import load_blueprint
from building_creator.application.commands.village import capture,merge
from building_creator.core.environment import EnvironmentDocument
from building_creator.core.city import CityDocument
import bpy
import tempfile
from pathlib import Path
from unittest.mock import patch


class VillageLinkedGroundNative(GroundModesIntegrationTests):
    def test_recover_original_link_requires_exact_selected_ground_and_revalidates(self):
        from building_creator.application.commands.village import remove
        from building_creator.blender.persistence import villages
        from building_creator.operators.village import _drafts,cancel_all
        env,city,vid,bps=self.village();source=self.source(x=0,z=0);source.rotation_euler.z=0;source.scale=(1,1,1);source.pop('future',None);self.scene.view_layers[0].update()
        desired,town,bindings=link_proposal(self.scene,env,city,vid,source);self.publish({'environment':desired,'city':town},external_bindings=bindings)
        linked=load_environment(self.scene);town=load_city(self.scene);gid=next(k for k,g in linked.data['grounds'].items() if g.get('owner_id')==vid);original=linked.data['grounds'][gid]
        copied,check=capture_ground(self.scene,linked,vid);check();preset=capture(copied,town,vid,{})
        deleted,remaining,_=remove(linked,town,vid,remove_terrain=True);self.publish({'environment':deleted,'city':remaining});wrong=self.source(x=300,z=0);self.scene.view_layers[0].update()
        before=self.state();resources=inventory();evidence=source_evidence(self.scene,source,include_resources=True)
        with tempfile.TemporaryDirectory() as tmp:
            path=villages.write(Path(tmp)/'original-link.bcvillage.json',preset)
            try:
                self.scene.bc_environment.ground=None
                self.assertEqual({'CANCELLED'},bpy.ops.building_creator.village(action='RECOVER',filepath=str(path),recover_link=True));self.assertEqual(before,self.state())
                self.scene.bc_environment.ground=wrong
                self.assertEqual({'CANCELLED'},bpy.ops.building_creator.village(action='RECOVER',filepath=str(path),recover_link=True));self.assertEqual(before,self.state());self.assertEqual(resources,inventory())
                self.scene.bc_environment.ground=source
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='RECOVER',filepath=str(path),recover_link=True));self.assertEqual(gid,_drafts[self.scene.as_pointer()]['recovery_link_id'])
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='CANCEL'));self.assertEqual(before,self.state());self.assertEqual(resources,inventory())
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='RECOVER',filepath=str(path),recover_link=True))
                old=source.data.vertices[0].co.copy();source.data.vertices[0].co.z+=1;source.data.update();self.scene.view_layers[0].update();changed=tuple(source.data.vertices[0].co)
                self.assertEqual({'CANCELLED'},bpy.ops.building_creator.village(action='APPLY'));self.assertEqual(changed,tuple(source.data.vertices[0].co));self.assertEqual(before,self.state());self.assertEqual(resources,inventory())
                source.data.vertices[0].co=old;source.data.update();self.scene.view_layers[0].update();self.assertEqual(evidence,source_evidence(self.scene,source,include_resources=True))
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='CANCEL'))
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='RECOVER',filepath=str(path),recover_link=True));self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='APPLY'))
                actual=load_environment(self.scene);self.assertEqual(original,actual.data['grounds'][gid]);self.assertEqual(evidence,source_evidence(self.scene,source,include_resources=True))
            finally:cancel_all()

    def test_backup_review_compares_linked_ground_copy_and_detects_changed_source(self):
        from building_creator.blender.persistence import villages
        from building_creator.operators.village import _backup_reviews,cancel_all
        env,city,vid,bps=self.village();source=self.source(x=0,z=0);source.rotation_euler.z=0;source.scale=(1,1,1);source.pop('future',None);self.scene.view_layers[0].update()
        desired,town,bindings=link_proposal(self.scene,env,city,vid,source);self.publish({'environment':desired,'city':town},external_bindings=bindings)
        env=load_environment(self.scene);city=load_city(self.scene);copied,check=capture_ground(self.scene,env,vid);check();portable=capture(copied,city,vid,{})
        before=self.state();resources=inventory();evidence=source_evidence(self.scene,source,include_resources=True)
        with tempfile.TemporaryDirectory() as tmp:
            path=villages.write(Path(tmp)/'ground-review.bcvillage.json',portable)
            try:
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.village_backup_review(filepath=str(path),village_id=vid));result=_backup_reviews[self.scene.as_pointer()]['result']
                self.assertTrue(result['documents_equal'],result);self.assertIn('ground.linked_snapshot',result['tested_resources']);self.assertFalse(result['deletion_authorized'])
                self.assertEqual(before,self.state());self.assertEqual(resources,inventory());self.assertEqual(evidence,source_evidence(self.scene,source,include_resources=True))
                source.data.vertices[0].co.z+=1;source.data.update();self.scene.view_layers[0].update();changed=tuple(source.data.vertices[0].co)
                self.assertEqual({'CANCELLED'},bpy.ops.building_creator.village_backup_review(filepath=str(path),village_id=vid));self.assertEqual(changed,tuple(source.data.vertices[0].co));self.assertEqual(before,self.state());self.assertEqual(resources,inventory())
            finally:cancel_all()

    def test_exact_recovery_of_portable_copied_ground_preserves_source(self):
        from building_creator.application.commands.village import remove
        from building_creator.blender.village_runtime import commit_steps
        from building_creator.blender.persistence import villages
        from building_creator.blender import runtime
        from building_creator.operators.village import cancel_all
        env,city,vid,bps=self.village();source=self.source(x=0,z=0);source.rotation_euler.z=0;source.scale=(1,1,1);source.pop('future',None);self.scene.view_layers[0].update()
        desired,town,bindings=link_proposal(self.scene,env,city,vid,source);self.publish({'environment':desired,'city':town},external_bindings=bindings)
        env=load_environment(self.scene);city=load_city(self.scene);evidence=source_evidence(self.scene,source,include_resources=True)
        copied,check=capture_ground(self.scene,env,vid);check();portable=capture(copied,city,vid,{})
        imported,town,designs,owner=merge(EnvironmentDocument(),CityDocument(),portable,[100,0,0]);separate=bpy.data.scenes.new('Private ground recovery');bpy.context.window.scene=separate
        with runtime.MutationGuard():drain(commit_steps(separate,None,imported,None,town,designs))
        saved=capture(imported,town,owner,{});deleted,remaining,_=remove(imported,town,owner,remove_terrain=True)
        with runtime.MutationGuard():drain(commit_steps(separate,imported,deleted,town,remaining))
        before=inventory();raw=(separate['bc_environment_document'],separate['bc_city_document'],separate['bc_environment_plan'])
        from building_creator.application.commands.village_exact_recovery import prepare as prepare_recovery
        from building_creator.blender.adapters.environment import EnvironmentAdapter
        recovery=prepare_recovery(deleted,remaining,saved);persist=EnvironmentAdapter.persist
        def fail_persist(adapter,*args):persist(adapter,*args);raise RuntimeError('injected copied ground recovery failure')
        with patch.object(EnvironmentAdapter,'persist',fail_persist),self.assertRaisesRegex(RuntimeError,'injected copied ground recovery failure'):
            with runtime.MutationGuard():drain(commit_steps(separate,deleted,recovery['environment'],remaining,recovery['city'],recovery['blueprints']))
        self.assertEqual(before,inventory());self.assertEqual(raw,(separate['bc_environment_document'],separate['bc_city_document'],separate['bc_environment_plan']))
        with tempfile.TemporaryDirectory() as tmp:
            path=villages.write(Path(tmp)/'recover.bcvillage.json',saved)
            try:
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='RECOVER',filepath=str(path)))
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='CANCEL'));self.assertEqual(before,inventory())
                self.assertEqual(raw,(separate['bc_environment_document'],separate['bc_city_document'],separate['bc_environment_plan']))
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='RECOVER',filepath=str(path)))
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='APPLY'))
                restored=load_environment(separate);self.assertEqual(imported.data['grounds'],restored.data['grounds'])
                obj=next(o for o in separate.objects if o.get('bc_ground_copy'));self.assertIsNot(obj.data,source.data);self.assertIsNot(obj.data.materials[0],source.data.materials[0])
                self.assertEqual(evidence,source_evidence(self.scene,source,include_resources=True))
            finally:cancel_all()
    def test_linked_ground_copy_preserves_custom_corner_normals(self):
        env,city,vid,bps=self.village(buildings=True)
        source=self.source(x=0,z=0);source.rotation_euler.z=0;source.scale=(1,1,1);source.pop('future',None)
        for face in source.data.polygons:face.use_smooth=True
        source.data.normals_split_custom_set([(0.2,0.1,0.974679434)]*len(source.data.loops))
        self.scene.view_layers[0].update()
        desired,town,bindings=link_proposal(self.scene,env,city,vid,source)
        self.publish({'environment':desired,'city':town},external_bindings=bindings)
        env=load_environment(self.scene);city=load_city(self.scene)
        before=self.state();evidence=source_evidence(self.scene,source,include_resources=True)
        copied,check=capture_ground(self.scene,env,vid);check()
        gid=next(k for k,g in copied.data['grounds'].items() if g.get('owner_id')==vid)
        normals=copied.data['grounds'][gid]['mesh']['corner_normals']
        self.assertEqual(len(normals),len(source.data.polygons))
        preset=capture(copied,city,vid,bps)
        merged,new_city,designs,new_vid=merge(EnvironmentDocument(),CityDocument(),preset,[100,0,0])
        separate=bpy.data.scenes.new('Portable normal ground');bpy.context.window.scene=separate
        from building_creator.blender import runtime
        from building_creator.blender.village_runtime import commit_steps
        with runtime.MutationGuard():drain(commit_steps(separate,None,merged,None,new_city,designs))
        result=next(o for o in separate.objects if o.get('bc_ground_copy'))
        self.assertTrue(result.data.has_custom_normals)
        for polygon,expected in zip(result.data.polygons,normals):
            for index,value in zip(polygon.loop_indices,expected):
                self.assertLess(sum((a-b)**2 for a,b in zip(result.data.corner_normals[index].vector,value)),1e-8)
        self.assertEqual(evidence,source_evidence(self.scene,source,include_resources=True));self.assertEqual(before,self.state())

    def test_generated_multitile_ground_snapshot_keeps_points_and_tiles(self):
        from copy import deepcopy
        from building_creator.generators.environment import hillside,EnvironmentGenerator
        from building_creator.core.values import new_id
        from building_creator.blender.ground_sources import target_objects
        env,city,vid,bps=self.village(buildings=True);preset=capture(env,city,vid,bps)
        raw=hillside(size=64,origin=(100,0,0),road=False);gid=next(iter(raw.data['grounds']));fid=new_id('frame')
        def add(d):
            d['frames'][fid]={'owner_id':env.building_id,'origin':[0,0,0],'yaw':0}
            d['grounds'][gid]={**deepcopy(raw.data['grounds'][gid]),'slope':[0,0],'amplitude':0,'owner_id':env.building_id,'frame_id':fid}
        env=env.edited(add);self.scene.bc_environment.ground=None;self.scene.bc_environment.ground_requested=False
        self.publish({'environment':env,'city':city});tiles=target_objects(self.scene,env,gid);self.assertGreater(len(tiles),1)
        merged,town,designs,other=merge(env,city,preset,[100,0,0],validate=False)
        desired,town,bindings=link_proposal(self.scene,merged,town,other,tiles[0]);self.import_commit(desired,town,designs,bindings)
        actual=load_environment(self.scene);before=self.state();ids=inventory();pointers=[o.data.as_pointer() for o in tiles]
        copied,check=capture_ground(self.scene,actual,other);check();self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
        alias=next(k for k,g in actual.data['grounds'].items() if g.get('owner_id')==other)
        ground=copied.data['grounds'][alias];self.assertEqual(sum(len(o.data.vertices) for o in tiles),len(ground['mesh']['vertices']))
        from building_creator.application.commands.ground import PORTABLE_LINK_SOURCE
        self.assertEqual(len(tiles),len(ground['extensions'][PORTABLE_LINK_SOURCE]['source_parts']))
        self.assertEqual(pointers,[o.data.as_pointer() for o in tiles]);self.assertTrue(any(e.component['semantic'].startswith('scatter:'+alias+':') for e in EnvironmentGenerator().generate(copied).components))
        portable=capture(copied,load_city(self.scene),other,designs)
        imported,imported_city,imported_designs,imported_vid=merge(EnvironmentDocument(),CityDocument(),portable,[0,0,0])
        separate=bpy.data.scenes.new('Portable tiled ground');bpy.context.window.scene=separate
        from building_creator.blender import runtime
        from building_creator.blender.village_runtime import commit_steps
        with runtime.MutationGuard():drain(commit_steps(separate,None,imported,None,imported_city,imported_designs))
        actual_copy=next(o for o in separate.objects if o.get('bc_ground_copy'))
        self.assertEqual(len(ground['mesh']['vertices']),len(actual_copy.data.vertices))
        self.assertTrue(all(actual_copy.data.as_pointer()!=p for p in pointers))
        imported_alias=next(k for k,g in imported.data['grounds'].items() if g.get('owner_id')==imported_vid)
        from building_creator.blender.adapters.environment import load_environment_plan
        self.assertTrue(any(e.component['semantic'].startswith('scatter:'+imported_alias+':') for e in load_environment_plan(separate).components))

    def test_actual_external_ground_snapshot_has_independent_portable_resources(self):
        env,city,vid,bps=self.village(buildings=True)
        source=self.source(x=0,z=0);source.rotation_euler.z=0;source.scale=(1,1,1);source.pop('future',None);self.scene.view_layers[0].update()
        desired,town,bindings=link_proposal(self.scene,env,city,vid,source)
        self.publish({'environment':desired,'city':town},external_bindings=bindings)
        env=load_environment(self.scene);city=load_city(self.scene);before=self.state();ids=inventory();signature=source_evidence(self.scene,source,include_resources=True)
        copied,check=capture_ground(self.scene,env,vid);self.assertEqual(before,self.state());self.assertEqual(ids,inventory());check()
        from building_creator.blender.adapters.environment import load_environment_plan
        from building_creator.generators.environment import EnvironmentGenerator
        source_gid=next(k for k,g in env.data['grounds'].items() if g.get('owner_id')==vid)
        def rows(plan):return sum(len(v) for e in plan.components if e.component['semantic'].startswith('scatter:'+source_gid+':') for v in e.geometry_value('groups').values())
        self.assertGreater(rows(load_environment_plan(self.scene)),0);self.assertEqual(rows(load_environment_plan(self.scene)),rows(EnvironmentGenerator().generate(copied)))
        blueprints={bid:load_blueprint(bid) for bid in city.data['designs']};preset=capture(copied,city,vid,blueprints)
        self.assertEqual('1.5.0',preset['version']);merged,new_city,designs,new_vid=merge(EnvironmentDocument(),CityDocument(),preset,[100,0,0])
        ground=next(g for g in merged.data['grounds'].values() if g.get('owner_id')==new_vid)
        self.assertEqual('MESH',ground['kind']);self.assertTrue(ground['material_refs']);self.assertEqual(len(source.data.vertices),len(ground['mesh']['vertices']))
        source.location.x+=.25;self.scene.view_layers[0].update()
        with self.assertRaises(ValueError):check()
        source.location.x-=.25;self.scene.view_layers[0].update();check()
        self.assertEqual(signature,source_evidence(self.scene,source,include_resources=True));self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
        with tempfile.TemporaryDirectory() as folder,patch('building_creator.blender.thumbnail_jobs.village'):
            path=Path(folder)/'linked.bcvillage.json'
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='SAVE',village_id=vid,filepath=str(path),include_linked_ground=True))
            from building_creator.blender.persistence.villages import read
            saved,_=read(path);self.assertEqual('1.5.0',saved['version'])
            self.assertEqual(before,self.state());self.assertEqual(signature,source_evidence(self.scene,source,include_resources=True))
        from building_creator.blender import runtime
        from building_creator.blender.village_runtime import commit_steps
        separate=bpy.data.scenes.new('Portable linked ground');bpy.context.window.scene=separate
        before_import=inventory();raw=tuple(separate.get(k) for k in ('bc_environment_document','bc_city_document','bc_environment_plan'))
        def fail(phase):
            if phase=='PRECOMMIT':raise RuntimeError('linked bundle failure')
        with runtime.MutationGuard(),self.assertRaisesRegex(Exception,'linked bundle failure'):drain(commit_steps(separate,None,merged,None,new_city,designs,fault=fail))
        self.assertEqual(before_import,inventory());self.assertEqual(raw,tuple(separate.get(k) for k in ('bc_environment_document','bc_city_document','bc_environment_plan')))
        with runtime.MutationGuard():drain(commit_steps(separate,None,merged,None,new_city,designs))
        copied_object=next(o for o in separate.objects if o.get('bc_ground_copy'))
        self.assertNotEqual(source.data.as_pointer(),copied_object.data.as_pointer());self.assertEqual(len(source.data.vertices),len(copied_object.data.vertices))
        self.assertNotEqual(source.data.materials[0].as_pointer(),copied_object.data.materials[0].as_pointer())
        self.assertEqual(signature,source_evidence(self.scene,source,include_resources=True))

