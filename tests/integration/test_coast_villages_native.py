from pathlib import Path
from unittest.mock import patch
import unittest,bpy
from building_creator.blender import environment_runtime
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter,facts
from building_creator.blender.adapters.city import load_city
from building_creator.blender.village_runtime import inventory,commit_steps,verify_capture
from building_creator.application.commands.village import group_existing,capture,merge
from building_creator.core.city import CityDocument
from building_creator.generators.sea import sea
from building_creator.validation.reconciliation import reconcile
from building_creator.application.services.transaction import TransactionFailure,Cancelled

E=Path(r'D:\BuildingCreatorDevelopment\full-goal-20261025\active-evidence\compositing-bundle')

class CoastVillagesNative(unittest.TestCase):
    def setUp(self):
        self._prev_dev_regions=environment_runtime._development_regions

    def tearDown(self):
        from building_creator.operators import village
        village.cancel_all();environment_runtime._development_regions=self._prev_dev_regions

    def state(self,sc):
        e=load_environment(sc)
        return (tuple(sc.get(k) for k in ('bc_environment_document','bc_environment_plan','bc_city_document','bc_city_plan')),inventory(),EnvironmentAdapter(sc).snapshot_signature(e.building_id))

    def consume(self,steps):
        for _ in steps:pass

    def physical(self,sc,e):return {o['bc_environment_component']:(o.as_pointer(),o.data.as_pointer(),tuple(map(tuple,o.matrix_world))) for o in EnvironmentAdapter(sc).objects(e.building_id)}

    def test_existing_legacy_sea_GROUP_keeps_all_native_meshes_wave_data_and_frame(self):
        bpy.ops.wm.open_mainfile(filepath=str(E/'ui-coast-265/Sea.blend'));sc=next(s for s in bpy.data.scenes if load_environment(s) and load_environment(s).data.get('coasts'));self.assertEqual(sc,bpy.context.scene)
        environment_runtime._development_regions=frozenset(('SEA',));e=load_environment(sc);before=self.physical(sc,e);raw=e.dumps()
        coast_obj=next(o for o in EnvironmentAdapter(sc).objects(e.building_id) if o.get('bc_coast_surface'));coast_component=coast_obj['bc_environment_component'];coast_facts=facts(coast_obj)
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='GROUP',name='Native coast frame'))
        a=load_environment(sc);c=load_city(sc);vid=next(iter(a.data['villages']));after=self.physical(sc,a)
        for key,physical in before.items():
            if key!=coast_component:self.assertEqual(physical,after[key])
            else:
                # GROUP changes the embedded coast profile's owner metadata;
                # its one surface mesh may be replaced. This is not a frame
                # move. Require exact complete native geometry/UV/material/
                # node/motion facts, stable object ID and identical matrix.
                self.assertEqual((physical[0],physical[2]),(after[key][0],after[key][2]));self.assertEqual(coast_facts,facts(coast_obj))
        self.assertEqual(set(e.data['coasts']),set(a.data['coasts']))
        for cid,v in e.data['coasts'].items():self.assertEqual({**v,'owner_id':vid},a.data['coasts'][cid])
        verify_capture(sc,a,c,village_id=vid);bundle=capture(a,c,vid,{});self.assertEqual(1,len(bundle['payload']['environment']['coasts']));self.assertEqual(raw,e.dumps())

    def test_independent_sea_import_mixed_scene_cancel_failure_mesh_reuse_and_motion(self):
        bpy.ops.wm.open_mainfile(filepath=str(E/'ui-landscape-villages-271/Landscapes.blend'));sc=bpy.data.scenes['Green isolated creation'];self.assertEqual(sc,bpy.context.scene)
        environment_runtime._development_regions=frozenset(('GREEN','INDUSTRIAL','SEA'));e=load_environment(sc);c=load_city(sc);before=self.state(sc);physical=self.physical(sc,e)
        source,city,vid=group_existing(sea(size=64),CityDocument().edited(lambda d:d.update(version='1.2.0')),'Coast source',_development_regions=('SEA',));bundle=capture(source,city,vid,{})
        a,b,designs,new=merge(e,c,bundle,[500.25,0,2.25],yaw=.27);self.assertFalse(designs);cid=next(iter(a.data['coasts']))
        def fault(phase):
            if phase=='BEFORE':raise RuntimeError('Coast import BEFORE fault')
        with self.assertRaisesRegex(RuntimeError,'BEFORE'):self.consume(commit_steps(sc,e,a,c,b,fault=fault))
        self.assertEqual(before,self.state(sc))
        touched=[]
        def cancelled():
            if any(o.get('bc_coast_surface')==cid for o in sc.objects):touched.append(True)
            return bool(touched)
        with self.assertRaises(TransactionFailure) as error:self.consume(commit_steps(sc,e,a,c,b,cancelled=cancelled))
        self.assertIsInstance(error.exception.__cause__,Cancelled);self.assertTrue(touched);self.assertEqual(before,self.state(sc))
        from building_creator.blender.adapters.environment_city import EnvironmentCityAdapter
        persist=EnvironmentCityAdapter.persist
        def fail(adapter,*args,**kw):persist(adapter,*args,**kw);raise RuntimeError('Coast import PERSIST fault')
        with patch.object(EnvironmentCityAdapter,'persist',fail):
            with self.assertRaisesRegex(TransactionFailure,'PERSIST'):self.consume(commit_steps(sc,e,a,c,b))
        self.assertEqual(before,self.state(sc));self.consume(commit_steps(sc,e,a,c,b))
        self.assertEqual('1.41.0',load_environment(sc).data['version']);after=self.physical(sc,a)
        for key,value in physical.items():self.assertEqual(value,after[key])
        self.assertEqual([],reconcile(load_environment_plan(sc),EnvironmentAdapter(sc).bindings(a.building_id)));verify_capture(sc,a,b,village_id=new)
        from building_creator.core.coasts import wave,height
        obj=next(o for o in sc.objects if o.get('bc_coast_surface')==cid);base=[tuple(v.co) for v in obj.data.vertices];record=a.data['coasts'][cid];observed=[]
        for frame in (1,120):
            sc.frame_set(frame);sc.view_layers[0].update();evaluated=obj.evaluated_get(sc.view_layers[0].depsgraph);mesh=evaluated.to_mesh()
            try:
                points=[tuple(v.co) for v in mesh.vertices];observed.append(points);seconds=frame*sc.render.fps_base/sc.render.fps
                for original,current in zip(base,points):
                    self.assertEqual(original[:2],current[:2]);self.assertAlmostEqual(original[2]+wave(record,*original[:2],seconds,'ANIME'),current[2],delta=8e-6)
                    self.assertGreaterEqual(current[2],height(record,*original[:2])-1e-7)
            finally:evaluated.to_mesh_clear()
        self.assertNotEqual(*observed);sc.frame_set(1)
