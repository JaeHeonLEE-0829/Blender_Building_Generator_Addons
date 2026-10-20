"""City identities, live design protection, transactional recovery and save/reopen."""
from pathlib import Path
import json
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src'))
import bpy
import building_creator
from building_creator.blender import runtime,city_catalog
from building_creator.blender.adapters.city import (
    CityAdapter,load_city,source_scene,source_collection,root_for,roots,discard_source)
from building_creator.blender.adapters.execution import load_blueprint,load_plan,object_facts
from building_creator.blender.adapters.editing import resolve_edit
from building_creator.blender.property_groups.settings import synchronize
from building_creator.application.services.city import CityService
from building_creator.application.services.transaction import TransactionFailure
from building_creator.core.city import CityDocument,placement
from building_creator.core.values import digest
from building_creator.profiles.authoring import create_blueprint
from building_creator.operators.city_jobs import commit_city
from building_creator.operators import city_jobs,jobs
from building_creator.operators.city import select_root


class CityIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        building_creator.register()

    @classmethod
    def tearDownClass(cls):
        building_creator.unregister()

    def setUp(self):
        self.original_name=bpy.context.scene.name
        self.scene=bpy.data.scenes.new('City integration test'); self.scene_name=self.scene.name
        bpy.context.window.scene=self.scene
        with runtime.MutationGuard():
            self.bp,self.plan,_=runtime.service(self.scene).generate(create_blueprint('HOUSE',parameters={
                'building.floor_count':1,'facade.bays':1,'vegetation.count':0,'roof.design':'MINIMAL',
                'site.width':8.,'site.depth':6.}))
        synchronize(self.scene.bc_settings,self.bp)
        self.did=self.bp.building_id
        self.old_objects={o['bc_component_id']:o.as_pointer() for o in self.scene.objects}

    def tearDown(self):
        city_jobs.cancel_all(); jobs.cancel_all()
        bpy.context.window.scene=bpy.data.scenes[self.original_name]
        scene=bpy.data.scenes.get(self.scene_name)
        if scene:
            city=load_city(scene)
            for o in list(scene.objects): bpy.data.objects.remove(o,do_unlink=True)
            if city:
                for did in city.data['designs']: discard_source(did)
            bpy.data.scenes.remove(scene)
        for library in list(bpy.data.scenes):
            if library.get('bc_city_design_id') and library['bc_city_design_id']==self.did:
                discard_source(self.did)
        for text in list(bpy.data.texts):
            if text.get('bc_building_id')==self.did: bpy.data.texts.remove(text)
        city_catalog.invalidate()

    def register(self):
        p=placement(self.did)
        city=CityDocument().edited(lambda d:(d['designs'].update({
            self.did:{'design_id':self.did,'name':'Small house'}}),
            d['placements'].update({p['placement_id']:p})))
        commit_city(self.scene,None,city)
        self.pid=p['placement_id']
        return city

    def add(self,x,did=None):
        city=load_city(self.scene); p=placement(did or self.did,(x,0,0),.25)
        commit_city(self.scene,city,city.edited(lambda d:d['placements'].update({p['placement_id']:p})))
        return p['placement_id']

    def drain(self,cancel_stage=None):
        op=next(iter(city_jobs._active)); start=time.monotonic()
        while city_jobs.running():
            if cancel_stage and runtime.monitor.recent()[0]['stage']==cancel_stage: runtime.monitor.cancel()
            op.modal(bpy.context,SimpleNamespace(type='TIMER',timer=op._timer))
            if time.monotonic()-start>60: self.fail('City job timed out')
            time.sleep(.001)
        return runtime.monitor.recent()[0]['state']

    def test_registration_preserves_source_and_repeated_instances_share(self):
        city=self.register()
        source=source_collection(self.did)
        self.assertEqual(self.old_objects,{o['bc_component_id']:o.as_pointer() for o in source.objects})
        pids=[self.add(15*(i+1)) for i in range(12)]
        self.assertEqual(13,len(roots(self.scene)))
        self.assertEqual(13,len({o['bc_city_placement_id'] for o in roots(self.scene)}))
        self.assertTrue(all(o.instance_collection==source for o in roots(self.scene)))
        self.assertEqual([],runtime.service(self.scene).health(self.bp,self.plan))
        self.assertEqual([],CityService(CityAdapter(self.scene),runtime.diagnostics()).health(load_city(self.scene)))

    def test_move_rotate_shared_edit_keeps_all_placements(self):
        self.register(); second=self.add(24)
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.city_change(
            action='MOVE',placement_id=self.pid,position=(3,22,2),yaw=1.1))
        before={o['bc_city_placement_id']:[list(r) for r in o.matrix_world] for o in roots(self.scene)}
        edited=self.bp.edited(lambda d:d['parameters'].update({'building.floor_count':3}))
        with runtime.MutationGuard(): bp,plan,_=runtime.service(self.scene).generate(edited,self.plan)
        self.assertEqual(before,{o['bc_city_placement_id']:[list(r) for r in o.matrix_world] for o in roots(self.scene)})
        self.assertEqual(3,bp.to_dict()['parameters']['building.floor_count'])
        self.assertEqual(root_for(self.scene,self.pid).instance_collection,root_for(self.scene,second).instance_collection)
        self.assertEqual([],runtime.service(self.scene).health(bp,plan))
        from building_creator.application.commands.designs import switch_profile
        switched=switch_profile(bp,'FACTORY')
        with runtime.MutationGuard(): bp,plan,_=runtime.service(self.scene).generate(switched,plan)
        self.assertEqual('FACTORY',bp.to_dict()['parameters']['building.type'])
        self.assertEqual(before,{o['bc_city_placement_id']:[list(r) for r in o.matrix_world] for o in roots(self.scene)})
        self.assertEqual([],CityService(CityAdapter(self.scene),runtime.diagnostics()).health(load_city(self.scene)))

    def test_fork_preserves_accepted_material_and_modifier_then_isolates(self):
        obj=next(o for o in self.scene.objects if o.type=='MESH' and o.get('bc_semantic','').startswith('FACADE'))
        modifier=obj.modifiers.new('User authored bevel','BEVEL'); modifier.width=.017
        material=bpy.data.materials.new('User authored surface')
        material.diffuse_color=(.2,.4,.6,1)
        obj.data.materials[0]=material
        target=next(o for o in self.scene.objects if o!=obj and o.type=='MESH')
        mirror=obj.modifiers.new('User mirror reference','MIRROR'); mirror.mirror_object=target
        self.bp,self.plan=resolve_edit(self.scene,obj,self.bp,self.plan,'ACCEPT',runtime.diagnostics())
        self.register(); second=self.add(20); select_root(bpy.context,self.pid)
        before=digest(object_facts(obj))
        with patch.object(city_catalog,'render_thumbnail',return_value=None):
            self.assertEqual({'RUNNING_MODAL'},bpy.ops.building_creator.city_prepare(
                mode='FORK',design_id=self.did,placement_id=self.pid))
            self.assertEqual('SUCCESS',self.drain(),runtime.monitor.recent()[0])
        fork=load_city(self.scene).data['placements'][self.pid]['design_id']
        self.assertNotEqual(fork,self.did)
        clones=list(source_collection(fork).objects)
        cloned=next(o for o in clones if any(m.name=='User authored bevel' for m in o.modifiers))
        self.assertAlmostEqual(.017,cloned.modifiers['User authored bevel'].width)
        self.assertEqual(material,cloned.data.materials[0])
        self.assertNotEqual(target,cloned.modifiers['User mirror reference'].mirror_object)
        self.assertEqual(fork,cloned.modifiers['User mirror reference'].mirror_object['bc_building_id'])
        other_matrix=root_for(self.scene,second).matrix_world.copy()
        bp=load_blueprint(fork).edited(lambda d:d['parameters'].update({'building.floor_count':2}))
        with runtime.MutationGuard(): runtime.service(self.scene).generate(bp,load_plan(fork))
        self.assertEqual(1,load_blueprint(self.did).to_dict()['parameters']['building.floor_count'])
        self.assertEqual(before,digest(object_facts(obj)))
        self.assertEqual(other_matrix,root_for(self.scene,second).matrix_world)
        self.assertEqual([],runtime.service(self.scene).health(load_blueprint(fork),load_plan(fork)))

    def test_partial_source_loss_blocks_placement_without_creating_roots(self):
        self.register()
        obj=next(iter(source_collection(self.did).objects))
        bpy.data.objects.remove(obj,do_unlink=True)
        health=CityService(CityAdapter(self.scene),runtime.diagnostics()).health(load_city(self.scene))
        self.assertIn('BC.EXTERNAL_EDIT.CONFLICT',[v[0] for v in health])
        self.assertEqual({'CANCELLED'},bpy.ops.building_creator.city_change(
            action='PLACE',design_id=self.did,position=(40,0,0)))
        self.assertEqual(1,len(roots(self.scene)))

    def test_cancel_preset_at_publish_removes_completed_unpublished_source(self):
        from building_creator.application.commands.designs import capture_preset
        from building_creator.blender.persistence import presets
        self.register()
        before={s.as_pointer() for s in bpy.data.scenes}
        with tempfile.TemporaryDirectory() as folder, patch.object(presets,'directory',return_value=Path(folder)), \
                patch.object(city_catalog,'render_thumbnail',return_value=None):
            path=presets.save(capture_preset(self.bp,'Cancel at publication'))
            city_catalog.invalidate()
            bpy.ops.building_creator.city_prepare(mode='PRESET',catalog_key='preset:'+path.name)
            self.assertEqual('CANCELLED',self.drain('PUBLISH'))
        self.assertEqual(before,{s.as_pointer() for s in bpy.data.scenes})
        self.assertEqual(1,len(load_city(self.scene).data['designs']))
        self.assertEqual(1,len(roots(self.scene)))

    def test_detached_objects_stay_in_original_scene(self):
        obj=next(o for o in self.scene.objects if o.type=='MESH')
        self.bp,self.plan=resolve_edit(self.scene,obj,self.bp,self.plan,'DETACH',runtime.diagnostics())
        obj.location.x+=2; self.scene.view_layers[0].update()
        before=digest(object_facts(obj)); self.register()
        self.assertIn(obj.name,self.scene.objects)
        self.assertNotIn(obj.name,source_collection(self.did).objects)
        self.assertEqual(before,digest(object_facts(obj)))
        self.assertEqual([],runtime.service(self.scene).health(self.bp,self.plan))

    def test_failed_registration_restores_links_and_source_texts(self):
        city=CityDocument().edited(lambda d:d['designs'].update({
            self.did:{'design_id':self.did,'name':'House'}}))
        adapter=CityAdapter(self.scene)
        with patch.object(adapter,'persist',side_effect=RuntimeError('injected disk failure')):
            with self.assertRaises(TransactionFailure) as error:
                CityService(adapter,runtime.diagnostics()).execute(None,city)
        self.assertTrue(error.exception.receipt['rollback']['succeeded'])
        self.assertIsNone(load_city(self.scene)); self.assertIsNone(source_scene(self.did))
        self.assertEqual(self.old_objects,{o['bc_component_id']:o.as_pointer() for o in self.scene.objects})
        self.assertEqual(self.bp.hash,load_blueprint(self.did).hash)
        self.assertFalse(any(o.get('bc_city_preview') for o in bpy.data.objects))

    def test_cancel_after_placement_mutation_leaves_no_ghost(self):
        old=self.register(); p=placement(self.did,(20,0,0))
        desired=old.edited(lambda d:d['placements'].update({p['placement_id']:p}))
        cancel={'yes':False}
        def progress(stage,**kw):
            if stage=='EVALUATE': cancel['yes']=True
        with self.assertRaises(TransactionFailure) as error:
            CityService(CityAdapter(self.scene),runtime.diagnostics()).execute(
                old,desired,cancelled=lambda:cancel['yes'],progress=progress)
        self.assertEqual('CANCELLED',error.exception.receipt['outcome'])
        self.assertEqual(old.hash,load_city(self.scene).hash)
        self.assertEqual(1,len(roots(self.scene)))

    def test_cancel_fork_removes_unpublished_design(self):
        self.register()
        before={s.as_pointer() for s in bpy.data.scenes}
        with patch.object(city_catalog,'render_thumbnail',return_value=None):
            bpy.ops.building_creator.city_prepare(mode='FORK',design_id=self.did,placement_id=self.pid)
            self.assertEqual('CANCELLED',self.drain('APPLY'))
        self.assertEqual(before,{s.as_pointer() for s in bpy.data.scenes})
        self.assertEqual(self.did,load_city(self.scene).data['placements'][self.pid]['design_id'])
        self.assertEqual(1,len(roots(self.scene)))

    def test_save_reopen_preserves_links_and_layout(self):
        self.register(); self.add(21)
        with runtime.MutationGuard():
            unused,_,_=runtime.service(self.scene).generate(create_blueprint('FACTORY',parameters={
                'building.floor_count':1,'facade.bays':1,'vegetation.count':0}))
        old=load_city(self.scene)
        commit_city(self.scene,old,old.edited(lambda d:d['designs'].update({
            unused.building_id:{'design_id':unused.building_id,'name':'Prepared but not placed'}})))
        expected=load_city(self.scene).dumps()
        with tempfile.TemporaryDirectory() as folder:
            path=str(Path(folder)/'city.blend')
            bpy.ops.wm.save_as_mainfile(filepath=path)
            bpy.ops.wm.open_mainfile(filepath=path)
            self.scene=bpy.data.scenes[self.scene_name]
            self.assertEqual(expected,load_city(self.scene).dumps())
            self.assertTrue(all(o.instance_collection==source_collection(self.did) for o in roots(self.scene)))
            self.assertEqual([],CityService(CityAdapter(self.scene),runtime.diagnostics()).health(load_city(self.scene)))
            self.assertEqual([],runtime.service(self.scene).health(load_blueprint(self.did),load_plan(self.did)))
            self.assertEqual([],runtime.service(self.scene).health(
                load_blueprint(unused.building_id),load_plan(unused.building_id)))

    def test_missing_binding_and_external_edits_are_detected(self):
        self.register()
        obj=root_for(self.scene,self.pid)
        obj.location.x=40; self.scene.view_layers[0].update()
        health=CityService(CityAdapter(self.scene),runtime.diagnostics()).health(load_city(self.scene))
        self.assertIn('BC.EXTERNAL_EDIT.CONFLICT',[v[0] for v in health])
        self.assertEqual([],runtime.service(self.scene).health(self.bp,self.plan))
        bpy.data.objects.remove(obj,do_unlink=True)
        health=CityService(CityAdapter(self.scene),runtime.diagnostics()).health(load_city(self.scene))
        self.assertIn('BC.BINDING.MISSING',[v[0] for v in health])

    def test_native_transform_adoption_and_duplicate_delete(self):
        self.register()
        obj=root_for(self.scene,self.pid)
        obj.location=(12,14,1); obj.rotation_euler.z=.8; self.scene.view_layers[0].update()
        select_root(bpy.context,self.pid)
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.city_change(action='ACCEPT_TRANSFORM'))
        p=load_city(self.scene).data['placements'][self.pid]
        self.assertEqual([12.,14.,1.],p['position']); self.assertAlmostEqual(.8,p['yaw'],places=6)
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.city_change(action='DUPLICATE',position=(40,0,0)))
        self.assertEqual(2,len(roots(self.scene)))
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.city_change(action='DELETE'))
        self.assertEqual(1,len(roots(self.scene)))
        self.assertEqual([],CityService(CityAdapter(self.scene),runtime.diagnostics()).health(load_city(self.scene)))

    def test_unready_preset_preparation_and_missing_texture_status(self):
        from building_creator.application.commands.designs import capture_preset
        from building_creator.blender.persistence import presets
        self.register()
        with tempfile.TemporaryDirectory() as folder, patch.object(presets,'directory',return_value=Path(folder)), \
                patch.object(city_catalog,'render_thumbnail',return_value=None):
            path=presets.save(capture_preset(self.bp,'Portable house'))
            city_catalog.invalidate(); key='preset:'+path.name
            self.assertFalse(city_catalog.entries(self.scene)[key]['ready'])
            bpy.ops.building_creator.city_prepare(mode='PRESET',catalog_key=key)
            self.assertEqual('SUCCESS',self.drain())
            ready=self.scene.bc_city.catalog
            self.assertTrue(city_catalog.entries(self.scene)[ready]['ready'])
            self.assertNotEqual(self.did,ready)
            self.assertTrue(city_catalog.entries(self.scene)[key]['ready'])
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.city_prepare(mode='PRESET',catalog_key=key))
            self.assertEqual(ready,self.scene.bc_city.catalog)
            self.add(25,ready)
            self.assertEqual(2,len(roots(self.scene)))
            missing=self.bp.edited(lambda d:d['parameters'].update({
                'material.wall_texture':'IMAGE','material.texture_color_image':str(Path(folder)/'missing.png')}))
            path=presets.save(capture_preset(missing,'Missing map'))
            city_catalog.invalidate()
            self.assertTrue(city_catalog.entries(self.scene)['preset:'+path.name]['missing'])

    def test_replacement_rechecks_bounds_and_preserves_transform(self):
        self.register(); second=self.add(18)
        other=create_blueprint('FACTORY',parameters={'building.floor_count':1,'facade.bays':1,
              'vegetation.count':0,'site.width':30.,'site.depth':12.})
        with runtime.MutationGuard(): bp,_,_=runtime.service(self.scene).generate(other)
        old=load_city(self.scene)
        commit_city(self.scene,old,old.edited(lambda d:d['designs'].update({
            bp.building_id:{'design_id':bp.building_id,'name':'Wide factory'}})))
        old_matrix=root_for(self.scene,self.pid).matrix_world.copy()
        self.assertEqual({'CANCELLED'},bpy.ops.building_creator.city_change(
            action='REPLACE',placement_id=self.pid,design_id=bp.building_id))
        self.scene.bc_city.block_overlap=False
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.city_change(
            action='REPLACE',placement_id=self.pid,design_id=bp.building_id))
        self.assertEqual(old_matrix,root_for(self.scene,self.pid).matrix_world)
        self.assertEqual({self.pid,second},set(city_catalog.overlapping_placements(self.scene)))


if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    if not result.wasSuccessful(): raise SystemExit(1)
