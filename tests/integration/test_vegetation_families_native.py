"""Actual installed v5 instances, user prototype preservation and rollback."""
from threading import Event
from unittest.mock import patch
import json
import bpy
from test_shared_ground_vegetation_native import SharedGroundVegetationNative
from building_creator.blender import vegetation_runtime as vr
from building_creator.blender.adapters.environment import EnvironmentAdapter,load_environment,load_environment_plan,facts
from building_creator.blender.village_runtime import inventory
from building_creator.core.vegetation_catalog import entries,instance_index,encode,resource_key
from building_creator.core.vegetation import rows

class VegetationFamiliesNative(SharedGroundVegetationNative):
    def setUp(self):
        super().setUp();s=self.scene.bc_environment;s.veg_kind='TREE';s.veg_family='1';s.veg_scale=.1;s.veg_radius=1;s.veg_spacing=1

    def test_all_33_actual_instances_asset_bindings_and_existing_native_prototypes(self):
        old_group=next(g for g in bpy.data.node_groups if g.get('bc_environment_scatter')=='ANIME:4')
        old_collection=next(n.inputs['Collection'].default_value for n in old_group.nodes if n.bl_idname=='GeometryNodeCollectionInfo')
        old=sorted(old_collection.objects,key=lambda o:o.name)
        # Test fixture: a user edit on an existing native source, never on the
        # author's original specimen. The family upgrade must copy that value.
        old[0].data.vertices[0].co.z+=.0123;old[0]['future_user_metadata']='keep this';old[0].data.update()
        old_values=[(o.as_pointer(),o.data.as_pointer(),facts(o),dict(o.items())) for o in old]
        q=vr.proposal(self.scene,[[267,25,0]]);self.assertTrue(q['report']['added']);self.publish(q)
        group=next(g for g in bpy.data.node_groups if g.get('bc_environment_scatter')==resource_key('ANIME',6,4))
        coll=next(n.inputs['Collection'].default_value for n in group.nodes if n.bl_idname=='GeometryNodeCollectionInfo');prototypes=sorted(coll.objects,key=lambda o:o.name)
        self.assertEqual(33,len(prototypes))
        for index,(kind,family,variant) in enumerate(entries()):
            p=prototypes[index];self.assertEqual(index,instance_index(kind,encode(kind,family,variant)));self.assertGreater(len(p.data.polygons),0)
            self.assertEqual(family,p['bc_vegetation_family']);self.assertEqual(variant,p['bc_vegetation_variant']);self.assertIn('asset_id',json.loads(p['bc_vegetation_asset']))
            if family==0:self.assertIs(old[instance_index(kind,variant,4)].data,p.data)
        self.assertEqual('keep this',prototypes[0]['future_user_metadata'])
        self.assertEqual(old_values,[(o.as_pointer(),o.data.as_pointer(),facts(o),dict(o.items())) for o in old])
        target=next(o for o in EnvironmentAdapter(self.scene).objects(self.env.building_id) if o.type=='MESH' and any(m.type=='NODES' and m.node_group==group for m in o.modifiers))
        self.assertTrue(all(27<=v.value<=29 for v in target.data.attributes['bc_kind'].data))
        for key in ('grounds','regions','roads','sites','parcels','frames','connections','facilities','utility_spans'):self.assertEqual(self.env.data.get(key),load_environment(self.scene).data.get(key))
        self.health()

    def test_family_allocation_failure_cancel_and_persist_restore_every_resource(self):
        q=vr.proposal(self.scene,[[267,25,0]]);self.assertTrue(q['report']['added']);raw=self.state();ids=inventory();native=self.physical()
        for phase in ('BEFORE','PRECOMMIT'):
            def fault(at):
                if at==phase:raise RuntimeError('Injected family '+phase)
            with self.assertRaisesRegex(Exception,'Injected family '+phase):self.publish(q,fault=fault)
            self.assertEqual(raw,self.state());self.assertEqual(ids,inventory());self.assertEqual(native,self.physical())
        stop=Event();apply=EnvironmentAdapter.apply
        def changed(adapter,change,context):
            result=apply(adapter,change,context)
            if change.after and change.after.geometry_value('kind')=='ENV_SCATTER':stop.set()
            return result
        with patch.object(EnvironmentAdapter,'apply',changed),self.assertRaises(Exception):self.publish(q,cancelled=stop.is_set)
        self.assertTrue(stop.is_set());self.assertEqual(raw,self.state());self.assertEqual(ids,inventory());self.assertEqual(native,self.physical())
        persist=EnvironmentAdapter.persist
        def wrong(adapter,*args):persist(adapter,*args);raise RuntimeError('Injected family persist')
        with patch.object(EnvironmentAdapter,'persist',wrong),self.assertRaisesRegex(Exception,'Injected family persist'):self.publish(q)
        self.assertEqual(raw,self.state());self.assertEqual(ids,inventory());self.assertEqual(native,self.physical());self.health()

    def test_pick_family_replace_variant_and_lock_preserve_native_identity(self):
        s=self.scene.bc_environment;s.veg_kind='ROCK';s.veg_family='3';s.veg_random_variant=False;s.veg_variant=2
        q=vr.proposal(self.scene,[[267,25,0]]);self.publish(q)
        row=next(p for k,p in rows(load_environment(self.scene).data['vegetation'][self.gid]) if p[6] in q['report']['added'])
        self.assertEqual(11,row[5]);vr.pick(self.scene,row[:3]);self.assertEqual('3',s.veg_family);self.assertEqual(2,s.veg_variant)
        locked=vr.proposal(self.scene,[row[:3]],'LOCK',entity_id=row[6]);self.publish(locked)
        s.veg_kind='TREE';s.veg_family='2';replaced=vr.proposal(self.scene,[row[:3]],'REPLACE');self.assertIn(row[6],replaced['report']['protected'])
        self.assertEqual(row,next(p for _,p in rows(replaced['environment'].data['vegetation'][self.gid]) if p[6]==row[6]));self.health()

    def test_published_resource5_reopen_and_explicit_edit_keep_old_native_prototypes(self):
        from pathlib import Path
        from building_creator.generators.environment import EnvironmentGenerator
        path=Path(r'D:\BuildingCreatorDevelopment\full-goal-20261025\active-evidence\vegetation-families-080\ui-native\VegetationFamilies.blend')
        bpy.ops.wm.open_mainfile(filepath=str(path));self.scene=bpy.data.scenes['BC vegetation families 080'];bpy.context.window.scene=self.scene
        self.env=load_environment(self.scene);self.city=__import__('building_creator.blender.adapters.city',fromlist=['load_city']).load_city(self.scene);self.gid=next(g for g,s in self.env.data['vegetation'].items() if s.get('resource_version')==5)
        raw=self.state();plan=load_environment_plan(self.scene);self.assertEqual(plan,EnvironmentGenerator().generate(self.env));self.assertFalse(self.env.read_only)
        group=next(g for g in bpy.data.node_groups if g.get('bc_environment_scatter')==resource_key('ANIME',5,4));coll=next(n.inputs['Collection'].default_value for n in group.nodes if n.bl_idname=='GeometryNodeCollectionInfo');before=[(p.as_pointer(),p.data.as_pointer(),facts(p),p['bc_vegetation_asset']) for p in coll.objects]
        row=rows(self.env.data['vegetation'][self.gid])[0][1];s=self.scene.bc_environment;s.veg_ground_id=self.gid;vr.pick(self.scene,row[:3]);q=vr.proposal(self.scene,[row[:3]],'EDIT',entity_id=row[6]);self.assertEqual(raw,self.state());self.assertEqual(5,q['environment'].data['vegetation'][self.gid]['resource_version']);self.publish(q)
        self.assertEqual(before,[(p.as_pointer(),p.data.as_pointer(),facts(p),p['bc_vegetation_asset']) for p in coll.objects]);self.assertEqual(row,rows(load_environment(self.scene).data['vegetation'][self.gid])[0][1]);self.health()

    def test_pick_roundtrip_exact_tiny_edit_and_cancel_failure_restore(self):
        import struct
        q=vr.proposal(self.scene,[[267,25,0]]);self.publish(q);row=next(p for _,p in rows(load_environment(self.scene).data['vegetation'][self.gid]) if p[6] in q['report']['added'])
        vr.pick(self.scene,row[:3]);s=self.scene.bc_environment
        nochange=vr.proposal(self.scene,[row[:3]],'EDIT',entity_id=row[6]);self.assertEqual(row,next(p for _,p in rows(nochange['environment'].data['vegetation'][self.gid]) if p[6]==row[6]))
        bits=struct.unpack('I',struct.pack('f',s.veg_yaw))[0];s.veg_yaw=struct.unpack('f',struct.pack('I',bits+1))[0];changed_yaw=s.veg_yaw;self.assertNotEqual(row[4],changed_yaw)
        q=vr.proposal(self.scene,[row[:3]],'EDIT',entity_id=row[6]);raw=self.state();ids=inventory();native=self.physical();stop=Event();apply=EnvironmentAdapter.apply
        def changed(adapter,change,context):
            result=apply(adapter,change,context)
            if change.after and change.after.geometry_value('kind')=='ENV_SCATTER':stop.set()
            return result
        with patch.object(EnvironmentAdapter,'apply',changed),self.assertRaises(Exception):self.publish(q,cancelled=stop.is_set)
        self.assertTrue(stop.is_set());self.assertEqual(raw,self.state());self.assertEqual(ids,inventory());self.assertEqual(native,self.physical())
        def fault(at):
            if at=='PRECOMMIT':raise RuntimeError('Injected precision PRECOMMIT')
        with self.assertRaisesRegex(Exception,'Injected precision PRECOMMIT'):self.publish(q,fault=fault)
        self.assertEqual(raw,self.state());self.assertEqual(ids,inventory());self.assertEqual(native,self.physical())
        self.publish(q);updated=next(p for _,p in rows(load_environment(self.scene).data['vegetation'][self.gid]) if p[6]==row[6]);self.assertEqual([*row[:4],changed_yaw,*row[5:]],updated)
        vr.refresh_pick(self.scene);same=vr.proposal(self.scene,[updated[:3]],'EDIT',entity_id=row[6]);self.assertEqual(updated,next(p for _,p in rows(same['environment'].data['vegetation'][self.gid]) if p[6]==row[6]))
        receipt=s.veg_pick_display;s.veg_pick_display=receipt.replace('"version": 1','"version": 2')
        with self.assertRaisesRegex(ValueError,'다시 확인'):vr.proposal(self.scene,[updated[:3]],'EDIT',entity_id=row[6])
        s.veg_pick_display=receipt;self.health()

    def test_legacy_procedural_pick_edit_projects_same_points_without_mutation(self):
        from building_creator.generators.environment import hillside
        from building_creator.application.services.environment import EnvironmentService
        from building_creator.application.services.diagnostics import Diagnostics
        from building_creator.application.commands.vegetation import prepare
        scene=bpy.data.scenes.new('Legacy procedural pick');bpy.context.window.scene=scene
        e=hillside(32,road=False);g=next(iter(e.data['grounds']));e=e.edited(lambda d:d['grounds'][g].update(slope=[0,0],amplitude=0));list(EnvironmentService(EnvironmentAdapter(scene),Diagnostics()).execute_steps(None,e,None))
        plan=load_environment_plan(scene);point=next(p for entry in plan.components if entry.geometry_value('kind')=='ENV_SCATTER' for values in entry.geometry_value('groups').values() for p in values)
        s=scene.bc_environment;s.veg_ground_id=g;raw=vr.signature(scene);ids=inventory();vr.pick(scene,point[:3]);projected,_=prepare(e,None,g,plan);original=next(p for _,p in rows(projected.data['vegetation'][g]) if p[6]==s.veg_selected)
        q=vr.proposal(scene,[point[:3]],'EDIT',entity_id=s.veg_selected);self.assertEqual(original,next(p for _,p in rows(q['environment'].data['vegetation'][g]) if p[6]==s.veg_selected));self.assertEqual(raw,vr.signature(scene));self.assertEqual(ids,inventory())
        with __import__('building_creator.blender.runtime',fromlist=['MutationGuard']).MutationGuard():
            from test_shared_ground_vegetation_native import drain
            drain(__import__('building_creator.blender.village_runtime',fromlist=['commit_steps']).commit_steps(scene,e,q['environment'],None,q['city'],input_validator=q['validate']))
        self.assertEqual(original,next(p for _,p in rows(load_environment(scene).data['vegetation'][g]) if p[6]==s.veg_selected));self.assertFalse(__import__('building_creator.validation.reconciliation',fromlist=['reconcile']).reconcile(load_environment_plan(scene),EnvironmentAdapter(scene).bindings(e.building_id)))
