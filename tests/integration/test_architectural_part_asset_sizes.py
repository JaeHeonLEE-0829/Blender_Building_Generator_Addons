"""Prepared focused native coverage for architectural exact-asset slot sizes.

These cases use the existing Asset capture, expert assignment and Building job
transaction. Fixture creation is API preparation, not a native UI claim.
"""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import bpy,json,time,unittest
from building_creator.blender import runtime,thumbnail_jobs
from building_creator.blender.adapters.execution import load_blueprint,load_plan,BlenderExecutionAdapter
from building_creator.blender.adapters.assets import capture_asset
from building_creator.blender.property_groups.settings import synchronize
from building_creator.blender.village_runtime import inventory
from building_creator.operators import jobs
from building_creator.profiles.authoring import create_blueprint


class ArchitecturalPartAssetSizesNative(unittest.TestCase):
    def setUp(self):
        self.previous=bpy.context.window.scene;self.scene=bpy.data.scenes.new('Private architectural part bounds');bpy.context.window.scene=self.scene
        self.before_ids=inventory();self.thumbs=patch.object(thumbnail_jobs,'design');self.thumbs.start()

    def tearDown(self):
        jobs.cancel_all();self.thumbs.stop();bpy.context.window.scene=self.previous
        # The entire test runs in an isolated process. Only its exact newly
        # created IDs are removed; no name-based/user-orphan cleanup.
        for obj in list(self.scene.objects):bpy.data.objects.remove(obj,do_unlink=True)
        bpy.data.scenes.remove(self.scene)
        for kind in ('texts','collections','meshes','materials','images','node_groups'):
            ids=getattr(bpy.data,kind)
            for value in list(ids):
                if value.as_pointer() not in self.before_ids[kind] and value.users==0:ids.remove(value)

    def finish(self):
        deadline=time.monotonic()+90
        while jobs._active:
            op=next(iter(jobs._active));op.modal(bpy.context,SimpleNamespace(type='TIMER',timer=op._timer));time.sleep(.001)
            if time.monotonic()>deadline:raise TimeoutError('Architectural part assignment did not finish')

    def fixture(self,semantic='EXTERIOR.BALCONY',style='SEOUL_LOWRISE',invalid=False):
        bp=create_blueprint('APARTMENT',parameters={'building.style':style,'building.floor_count':2,'vegetation.count':0})
        bp=bp.edited(lambda d:d['extensions'].update({'vendor.fixture':{'opaque':[1,2,3]}}))
        with runtime.MutationGuard():bp,plan,_=runtime.service(self.scene).generate(bp)
        synchronize(self.scene.bc_settings,bp)
        cid=next(k for k,c in bp.to_dict()['components'].items() if c['semantic']==semantic);part=next(o for o in self.scene.objects if o.get('bc_component_id')==cid)
        mesh=part.data.copy();source=bpy.data.objects.new('Private independent part source',mesh);self.scene.collection.objects.link(source)
        # Source geometry is local, independent, identity-transformed; the
        # existing component owns placement. No copied building transform.
        vertices=[tuple(v.co) for v in mesh.vertices];dims=[max(p[i] for p in vertices)-min(p[i] for p in vertices) for i in range(3)]
        compatibility={k:[] for k in ('building_types','architectural_styles','regions','eras','hosts','render_styles','required_capabilities')}
        if semantic=='EXTERIOR.BALCONY':compatibility['size_range']={'min':[.0001]*3,'max':[100,100,.001] if invalid else [v+.0001 for v in dims]}
        asset=capture_asset(source,semantic,compatibility=compatibility,thumbnail=False)
        for obj in self.scene.objects:obj.select_set(False)
        part.select_set(True);self.scene.view_layers[0].objects.active=part
        a=asset.to_dict();self.scene.bc_settings.asset_target=part;self.scene.bc_settings.asset_choice=a['asset_id']+'@'+a['version']
        return bp,plan,cid,part,source,asset

    def test_valid_bounded_balcony_uses_actual_assignment_keeps_geometry_ids_and_unknowns(self):
        bp,plan,cid,part,source,asset=self.fixture();vertices=[tuple(v.co) for v in part.data.vertices];matrix=tuple(map(tuple,part.matrix_world));raw=bp.dumps()
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.action(action='ASSIGN_ASSET'));self.finish()
        self.assertEqual('SUCCESS',runtime.monitor.recent()[0]['state'])
        current=load_blueprint(bp.building_id);now=load_plan(bp.building_id)
        self.assertEqual(set(plan.by_id),set(now.by_id));self.assertEqual(asset.to_dict()['asset_id'],current.to_dict()['asset_bindings'][cid]['asset_id']);self.assertEqual({'opaque':[1,2,3]},current.to_dict()['extensions']['vendor.fixture'])
        self.assertEqual(vertices,[tuple(v.co) for v in part.data.vertices]);self.assertEqual(matrix,tuple(map(tuple,part.matrix_world)));self.assertEqual(vertices,[tuple(v.co) for v in source.data.vertices]);self.assertNotEqual(raw,current.dumps())
        self.assertEqual([],runtime.service(self.scene).health(current,now))

    def test_invalid_bounded_balcony_failure_preserves_exact_raw_plan_native_and_resource_inventory(self):
        bp,plan,cid,part,source,asset=self.fixture(invalid=True);ids=inventory();vertices=[tuple(v.co) for v in part.data.vertices];pointer=part.data.as_pointer()
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.action(action='ASSIGN_ASSET'));self.finish()
        self.assertEqual('FAILED',runtime.monitor.recent()[0]['state']);self.assertEqual(bp.dumps(),load_blueprint(bp.building_id).dumps());self.assertEqual(plan.hash,load_plan(bp.building_id).hash)
        self.assertEqual(ids,inventory());self.assertEqual(pointer,part.data.as_pointer());self.assertEqual(vertices,[tuple(v.co) for v in part.data.vertices])

    def test_locked_and_detached_balcony_assignment_remains_explicitly_blocked(self):
        bp,plan,cid,part,source,asset=self.fixture()
        target_stage=bp.to_dict()['components'][cid]['extensions']['org.buildingcreator.authoring']['stage'];self.scene.bc_settings.stage=target_stage
        for action in ('LOCK','DETACH'):
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.action(action=action));self.finish();before=load_blueprint(bp.building_id).dumps();old=load_plan(bp.building_id).hash;ids=inventory()
            current=load_blueprint(bp.building_id).to_dict()
            if action=='LOCK':self.assertTrue(any(s['stage_type']==target_stage and s['state']=='LOCKED' for s in current['stage_graph']['nodes'].values()))
            else:self.assertEqual('DETACHED',current['components'][cid]['state']['generation'])
            try:result=bpy.ops.building_creator.action(action='ASSIGN_ASSET')
            except RuntimeError as exc:self.assertIn('attached',str(exc));result={'CANCELLED'}
            self.assertEqual({'CANCELLED'},result);self.assertEqual(before,load_blueprint(bp.building_id).dumps());self.assertEqual(old,load_plan(bp.building_id).hash);self.assertEqual(ids,inventory())
            if action=='LOCK':
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.action(action='LOCK'));self.finish()

    def test_actual_assignment_write_failure_and_cancel_restore_original_resources(self):
        bp,plan,cid,part,source,asset=self.fixture();ids=inventory();vertices=[tuple(v.co) for v in part.data.vertices];data_pointer=part.data.as_pointer();apply=BlenderExecutionAdapter.apply
        for mode in ('FAIL','CANCEL'):
            seen=[]
            def mutate(adapter,*args):
                result=apply(adapter,*args);seen.append(mode)
                if mode=='FAIL':raise RuntimeError('Architectural part native write fault')
                next(iter(jobs._active))._task.request_cancel();return result
            with patch.object(BlenderExecutionAdapter,'apply',mutate):
                self.assertEqual({'FINISHED'},bpy.ops.building_creator.action(action='ASSIGN_ASSET'));self.finish()
            self.assertTrue(seen,mode);self.assertEqual('ROLLED_BACK' if mode=='FAIL' else 'CANCELLED',runtime.monitor.recent()[0]['state'])
            self.assertEqual(bp.dumps(),load_blueprint(bp.building_id).dumps());self.assertEqual(plan.hash,load_plan(bp.building_id).hash);self.assertEqual(ids,inventory());self.assertEqual(data_pointer,part.data.as_pointer());self.assertEqual(vertices,[tuple(v.co) for v in part.data.vertices]);self.assertEqual(vertices,[tuple(v.co) for v in source.data.vertices])
