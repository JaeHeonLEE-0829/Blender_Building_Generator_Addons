from pathlib import Path
from unittest.mock import patch
import json,sys,unittest,bpy
from building_creator.blender import environment_runtime
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter,facts
from building_creator.blender.adapters.city import load_city
from building_creator.blender.village_runtime import inventory,commit_steps
from building_creator.application.commands.village import remove
from building_creator.application.commands.environment import validate_change
from building_creator.core.coast_retirement import KEY,known
from building_creator.validation.reconciliation import reconcile
from building_creator.application.services.transaction import TransactionFailure,Cancelled

E=Path(r'D:\BuildingCreatorDevelopment\full-goal-20261025\active-evidence\compositing-bundle')

class CoastRetirementNative(unittest.TestCase):
    modes=(False,True)
    def setUp(self):self._prev_dev_regions=environment_runtime._development_regions
    def tearDown(self):environment_runtime._development_regions=self._prev_dev_regions
    def opened(self):
        bpy.ops.wm.open_mainfile(filepath=str(E/'ui-coast-villages-275/Coastal-villages.blend'));sc=bpy.data.scenes['Sea isolated development'];self.assertEqual(sc,bpy.context.scene);environment_runtime._development_regions=frozenset(('SEA','GREEN'));e=load_environment(sc);c=load_city(sc);cid=next(iter(e.data['coasts']));v=e.data['coasts'][cid]['owner_id'];return sc,e,c,cid,v
    def state(self,sc,e):return (tuple(sc.get(k) for k in ('bc_environment_document','bc_environment_plan','bc_city_document','bc_city_plan')),inventory(),EnvironmentAdapter(sc).snapshot_signature(e.building_id))
    def consume(self,steps):
        for _ in steps:pass

    def test_keep_surface_and_remove_terrain_cancel_failure_exact_history_and_other_groves(self):
        outcomes=[]
        for remove_terrain in self.modes:
            sc,e,c,cid,v=self.opened();before=self.state(sc,e);coast=next(o for o in sc.objects if o.get('bc_coast_surface')==cid);old_mesh=coast.data;old_facts=facts(coast)
            derived={kind:[(value.as_pointer(),value.name) for value in getattr(bpy.data,kind) if (kind=='materials' and value.get('bc_material_key') and value in list(old_mesh.materials)) or (kind=='node_groups' and value.get('bc_coast_motion') and any(m.type=='NODES' and m.node_group==value for m in coast.modifiers))] for kind in ('materials','node_groups')}
            a,b,_=remove(e,c,v,remove_terrain=remove_terrain);validate_change(e,a);touched=[]
            def cancelled():
                # DELETE stages objects until the irreversible commit. Its
                # cancellable native mutation is the persisted Scene document;
                # RETAIN_SURFACE also replaces the metadata-bearing surface.
                if sc.get('bc_environment_document')!=before[0][0] or not remove_terrain and coast.data!=old_mesh:touched.append(True)
                return bool(touched)
            with self.assertRaises(TransactionFailure) as error:self.consume(commit_steps(sc,e,a,c,b,cancelled=cancelled))
            self.assertIsInstance(error.exception.__cause__,Cancelled);self.assertTrue(touched);self.assertEqual(before,self.state(sc,e))
            from building_creator.blender.adapters.environment_city import EnvironmentCityAdapter
            original=EnvironmentCityAdapter.persist
            def fail(adapter,*args,**kw):original(adapter,*args,**kw);raise RuntimeError('Coast retirement PERSIST fault')
            with patch.object(EnvironmentCityAdapter,'persist',fail):
                with self.assertRaisesRegex(TransactionFailure,'PERSIST'):self.consume(commit_steps(sc,e,a,c,b))
            self.assertEqual(before,self.state(sc,e));self.consume(commit_steps(sc,e,a,c,b));after=load_environment(sc);self.assertEqual(a.dumps(),after.dumps());self.assertTrue(known(after.data['extensions'][KEY]));self.assertEqual([],reconcile(load_environment_plan(sc),EnvironmentAdapter(sc).bindings(a.building_id)))
            if remove_terrain:
                self.assertFalse([o for o in sc.objects if o.get('bc_coast_surface')==cid])
                leftovers={kind:[name for pointer,name in values if any(v.as_pointer()==pointer and v.users==0 for v in getattr(bpy.data,kind))] for kind,values in derived.items()}
                self.assertFalse(any(leftovers.values()),leftovers)
            else:self.assertEqual(old_facts,facts(coast))
            outcomes.append({'remove_terrain':remove_terrain,'cancel_after_actual_mutation_exact':True,'PERSIST_failure_exact':True,'history_exact':True,'other_grove_authority_preserved':True})
        O=Path(sys.argv[sys.argv.index('--')+1]);(O/'retirement-outcomes.json').write_text(json.dumps(outcomes,indent=2),encoding='utf8')

    def test_direct_native_coast_UV_change_blocks_destructive_UI_operator(self):
        sc,e,c,cid,v=self.opened();obj=next(o for o in sc.objects if o.get('bc_coast_surface')==cid);uv=obj.data.uv_layers['CoastCoord'].data[0];before=tuple(uv.uv);raw=sc.get('bc_environment_document');uv.uv.x+=.013
        try:
            self.assertEqual({'CANCELLED'},bpy.ops.building_creator.village(action='DELETE',village_id=v,remove_terrain=True));self.assertEqual(raw,sc.get('bc_environment_document'));self.assertNotEqual(before,tuple(uv.uv))
        finally:uv.uv=before

    def test_removal_keeps_resources_still_used_by_unmanaged_object(self):
        sc,e,c,cid,v=self.opened();coast=next(o for o in sc.objects if o.get('bc_coast_surface')==cid)
        user=bpy.data.objects.new('Independent user resource keeper',coast.data);sc.collection.objects.link(user);user.location=(1000,0,0)
        group=next(m.node_group for m in coast.modifiers if m.type=='NODES');user.modifiers.new('User motion reference','NODES').node_group=group;sc.view_layers[0].update();before=facts(user);mesh=user.data
        a,b,_=remove(e,c,v,remove_terrain=True);self.consume(commit_steps(sc,e,a,c,b));self.assertEqual(before,facts(user));self.assertEqual(mesh,user.data);self.assertEqual(group,user.modifiers[0].node_group)

    def test_empty_retirement_cleanup_never_enumerates_native_libraries(self):
        from building_creator.blender import coast_materials
        self.assertEqual({'materials':{},'node_groups':{}},coast_materials.retirement_candidates([]))
        with patch.object(coast_materials,'bpy',object()):
            self.assertEqual({'materials':0,'node_groups':0},coast_materials.release_retired({'materials':{},'node_groups':{}}))

    def test_unknown_native_material_metadata_refuses_removal_with_exact_restore(self):
        sc,e,c,cid,v=self.opened();coast=next(o for o in sc.objects if o.get('bc_coast_surface')==cid);material=coast.data.materials[0];material['future_user_metadata']={'keep':False};before=self.state(sc,e)
        a,b,_=remove(e,c,v,remove_terrain=True)
        with self.assertRaisesRegex(TransactionFailure,'미지 메타데이터'):self.consume(commit_steps(sc,e,a,c,b))
        self.assertEqual(before,self.state(sc,e));self.assertEqual({'keep':False},material['future_user_metadata'].to_dict());self.assertIn(v,load_environment(sc).data['villages'])
