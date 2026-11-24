"""Focused new lock action with the existing explicit City source/fork path."""
import bpy
from test_design_scope_native import DesignScopeNative
from building_creator.blender.adapters.city import load_city,source_scene
from building_creator.blender.adapters.execution import load_blueprint,load_plan
from building_creator.blender.property_groups.settings import synchronize
from building_creator.blender.design_edit_scope import require
from building_creator.blender import runtime


class ComponentLockScopeNative(DesignScopeNative):
    def tearDown(self):
        from building_creator.operators.city_jobs import cancel_all
        bpy.context.window.scene=self.scene;cancel_all();super().tearDown()

    def source_target(self,bid):
        source=source_scene(bid);bpy.context.window.scene=source;bp=load_blueprint(bid);synchronize(source.bc_settings,bp)
        cid=next(k for k,v in bp.to_dict()['components'].items() if 'WINDOW' in v['semantic'])
        for o in source.objects:o.select_set(False)
        part=next(o for o in source.objects if o.get('bc_component_id')==cid);part.select_set(True);source.view_layers[0].objects.active=part
        return bp,cid,part

    def test_component_lock_all_preserves_shared_placement_and_city_authority(self):
        before=self.fixture();city_raw=before.dumps();bp,cid,part=self.source_target(self.bid);old=set(load_plan(self.bid).by_id)
        self.assertEqual('ALL',require(bpy.context,self.bid)['scope']);self.assertEqual(2,len(require(bpy.context,self.bid)['placements']))
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.action(action='COMPONENT_LOCK'));self.finish()
        self.assertEqual('SUCCESS',runtime.monitor.recent()[0]['state']);self.assertEqual('LOCKED',load_blueprint(self.bid).component(cid)['state']['lock']);self.assertEqual(old,set(load_plan(self.bid).by_id))
        self.assertEqual(city_raw,load_city(self.scene).dumps());bpy.context.window.scene=self.scene;self.auto_health()

    def test_component_lock_explicit_one_fork_keeps_original_shared_design_unchanged(self):
        before=self.fixture();original_raw=load_blueprint(self.bid).dumps();original_plan=load_plan(self.bid).hash
        self.assertEqual({'RUNNING_MODAL'},bpy.ops.building_creator.city_edit(scope='ONE'));self.finish(city=True)
        city=load_city(self.scene);did=city.data['placements'][self.pid]['design_id'];self.assertNotEqual(self.bid,did)
        raw=city.dumps();bp,cid,part=self.source_target(did);self.assertEqual(1,len(require(bpy.context,did)['placements']))
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.action(action='COMPONENT_LOCK'));self.finish()
        self.assertEqual('SUCCESS',runtime.monitor.recent()[0]['state']);self.assertEqual('LOCKED',load_blueprint(did).component(cid)['state']['lock'])
        self.assertEqual(original_raw,load_blueprint(self.bid).dumps());self.assertEqual(original_plan,load_plan(self.bid).hash);self.assertEqual(raw,load_city(self.scene).dumps())
        bpy.context.window.scene=self.scene;self.auto_health()
