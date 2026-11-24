import unittest
from pathlib import Path
import bpy
from building_creator.blender import environment_runtime
from building_creator.blender.adapters.environment import EnvironmentAdapter,load_environment,load_environment_plan
from building_creator.blender.adapters.city import load_city
from building_creator.blender.village_runtime import inventory,verify_capture
from building_creator.operators import village
from building_creator.validation.reconciliation import reconcile

E=Path(r'D:\BuildingCreatorDevelopment\full-goal-20261025\active-evidence\compositing-bundle')


class LandscapeVillagesNative(unittest.TestCase):
    def setUp(self):self._prev_dev_regions=environment_runtime._development_regions
    def tearDown(self):village.cancel_all();environment_runtime._development_regions=self._prev_dev_regions

    def opened(self,path,kind):
        bpy.ops.wm.open_mainfile(filepath=str(E/path));sc=next(s for s in bpy.data.scenes if s.get('bc_environment_document') and any(r['kind']==kind for r in load_environment(s).data['regions'].values()));bpy.context.window.scene=sc;environment_runtime._development_regions=frozenset((kind,));return sc

    def physical(self,sc,e):
        return {o['bc_environment_component']:(o.as_pointer(),o.data.as_pointer(),tuple(map(tuple,o.matrix_world))) for o in EnvironmentAdapter(sc).objects(e.building_id)}

    def check_group(self,sc):
        env=load_environment(sc);city=load_city(sc);old_plan=load_environment_plan(sc);before=self.physical(sc,env);fid=next(iter(env.data['frames']));old_frame=env.data['frames'][fid];city_places={k:{a:b for a,b in p.items() if a!='owner_id'} for k,p in city.data['placements'].items()}
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='GROUP',name='Native existing landscape frame'),sc.bc_environment.message);actual=load_environment(sc);town=load_city(sc);vid=next(iter(actual.data['villages']));self.assertEqual([fid],list(actual.data['frames']));self.assertEqual({**old_frame,'owner_id':vid},actual.data['frames'][fid]);self.assertEqual(before,self.physical(sc,actual));self.assertEqual(set(old_plan.by_id),set(load_environment_plan(sc).by_id));self.assertEqual(city_places,{k:{a:b for a,b in p.items() if a!='owner_id'} for k,p in town.data['placements'].items()});verify_capture(sc,actual,town,village_id=vid);self.assertEqual([],reconcile(load_environment_plan(sc),EnvironmentAdapter(sc).bindings(actual.building_id)));return actual,town,vid

    def test_existing_UI_crop_and_grove_samples_group_without_mesh_replacement_and_restore_failure(self):
        for path,kind in [('ui-green-groves-270/Green.blend','GREEN'),('ui-cultivation-resume-269/Cultivation.blend','COUNTRYSIDE')]:
            sc=self.opened(path,kind);env=load_environment(sc);obj=next(iter(EnvironmentAdapter(sc).objects(env.building_id)));obj['future_user_field']={'values':[1,2,3],'flag':False,'label':'keep'}
            if kind=='COUNTRYSIDE':
                from building_creator.blender.adapters.environment_city import EnvironmentCityAdapter
                raw={s.as_pointer():tuple(s.get(k) for k in ('bc_environment_document','bc_environment_plan','bc_city_document','bc_city_plan')) for s in bpy.data.scenes};before=inventory();signature=EnvironmentAdapter(sc).snapshot_signature(env.building_id);original=EnvironmentCityAdapter.persist
                def fail(self,*a,**kw):original(self,*a,**kw);raise RuntimeError('C existing frame GROUP persist fault')
                EnvironmentCityAdapter.persist=fail
                try:self.assertEqual({'CANCELLED'},bpy.ops.building_creator.village(action='GROUP',name='Failing crop group'))
                finally:EnvironmentCityAdapter.persist=original
                self.assertEqual(raw,{s.as_pointer():tuple(s.get(k) for k in ('bc_environment_document','bc_environment_plan','bc_city_document','bc_city_plan')) for s in bpy.data.scenes});self.assertEqual(before,inventory());self.assertEqual(signature,EnvironmentAdapter(sc).snapshot_signature(env.building_id))
            actual,town,vid=self.check_group(sc);self.assertEqual({'values':[1,2,3],'flag':False,'label':'keep'},obj['future_user_field'].to_dict())
            if kind=='COUNTRYSIDE':
                from building_creator.blender.cultivation_runtime import contacts
                contacts(sc,actual,load_environment_plan(sc))
            else:
                from building_creator.blender.facility_runtime import contacts
                contacts(sc,actual,load_environment_plan(sc))

    def test_existing_nonzero_industrial_sample_fences_yards_power_Blueprints_and_other_scenes_preserved(self):
        sc=self.opened('ui-districts-268/Districts.blend','INDUSTRIAL');others={s.as_pointer():tuple(s.get(k) for k in ('bc_environment_document','bc_environment_plan','bc_city_document','bc_city_plan')) for s in bpy.data.scenes if s!=sc};actual,town,vid=self.check_group(sc)
        self.assertEqual(others,{s.as_pointer():tuple(s.get(k) for k in ('bc_environment_document','bc_environment_plan','bc_city_document','bc_city_plan')) for s in bpy.data.scenes if s!=sc})
        from building_creator.blender.facility_runtime import contacts as facilities
        from building_creator.blender.yard_runtime import contacts as yards
        from building_creator.blender.utility_contacts import contacts as wires
        from building_creator.blender.fence_runtime import contacts as fence
        plan=load_environment_plan(sc);facilities(sc,actual,plan);yards(sc,actual,plan);wires(sc,actual,plan)
        for f in actual.data['fences'].values():fence(sc,actual,plan,f)
