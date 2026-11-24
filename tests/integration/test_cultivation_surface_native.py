import json,unittest
from pathlib import Path
import bpy
from test_cultivation_edit_native import CultivationEditNative
from building_creator.application.commands.cultivation import edit
from building_creator.application.commands.parcels import edit as parcel_edit
from building_creator.application.commands.environment import height_stroke
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter
from building_creator.blender.adapters.city import load_city
from building_creator.blender.village_runtime import inventory,commit_steps
from building_creator.blender.cultivation_runtime import contacts
from building_creator.operators import cultivation,parcels
from building_creator.validation.reconciliation import reconcile


class CultivationSurfaceNative(CultivationEditNative):
    def tearDown(self):
        parcels.cancel_all();super().tearDown()

    def prepare_surface(self,concave=False):
        sc=self.scene;e=load_environment(sc);city=load_city(sc);new=edit(e,self.pid,follow_terrain=True);p=new.data['parcels'][self.pid]
        a,b=p['polygon'][0];c,d=p['polygon'][2]
        if concave:
            x=a+(c-a)*.6;y=b+(d-b)*.6
            for action,index,pos in [('MOVE',2,[c,y]),('ADD',2,[x,y]),('ADD',3,[x,d])]:new,city,_=parcel_edit(new,city,p['region_id'],self.pid,action,index=index,position=pos)
            new=height_stroke(new,p['ground_id'],[a+8,b+8],9.,.8)
        for _ in commit_steps(sc,e,new,load_city(sc),city):pass
        contacts(sc,new,load_environment_plan(sc));return new

    def test_sloped_concave_existing_boundary_operator_and_native_contacts_preserve_other_resources(self):
        sc=self.scene;s=sc.bc_environment;e=self.prepare_surface(concave=True);old=load_environment_plan(sc)
        bpy.ops.building_creator.cultivation_edit(action='LOAD');self.assertTrue(s.cultivation_follow_terrain)
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.cultivation_edit(action='BOUNDARY'));self.assertEqual(self.pid,s.parcel_selection_id)
        p=e.data['parcels'][self.pid];s.parcel_index=1;s.parcel_position=[p['polygon'][0][0]+.25,p['polygon'][0][1]+.15]
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.parcel_boundary(action='PREVIEW'),s.message)
        draft=parcels._drafts[sc.as_pointer()]['proposal'];expected=draft['environment'];self.assertEqual(p['point_ids'],expected.data['parcels'][self.pid]['point_ids'])
        changed={c.component_id for c in draft['plan'].components if c.hash!=old.by_id[c.component_id].hash}
        self.assertEqual({'parcel:'+self.pid,'cultivation:'+self.pid},{draft['plan'].by_id[i].component['semantic'] for i in changed})
        kept={o['bc_environment_component']:(o.as_pointer(),o.data.as_pointer()) for o in EnvironmentAdapter(sc).objects(e.building_id) if o['bc_environment_component'] not in changed}
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.parcel_boundary(action='APPLY'),s.message)
        self.assertEqual(expected.dumps(),sc['bc_environment_document']);self.assertEqual(kept,{o['bc_environment_component']:(o.as_pointer(),o.data.as_pointer()) for o in EnvironmentAdapter(sc).objects(e.building_id) if o['bc_environment_component'] in kept})
        contacts(sc,expected,load_environment_plan(sc));self.assertEqual([],reconcile(load_environment_plan(sc),EnvironmentAdapter(sc).bindings(e.building_id)))
        crop=next(c for c in load_environment_plan(sc).components if c.component['semantic']=='cultivation:'+self.pid)
        self.assertGreater(max(v[2] for v in crop.geometry_value('support_points')),.5)

    def test_actual_mutation_cancel_failure_and_native_edit_protection(self):
        from building_creator.application.services.transaction import Cancelled,TransactionFailure
        from building_creator.blender.adapters.environment_city import EnvironmentCityAdapter
        sc=self.scene;s=sc.bc_environment;self.prepare_surface(concave=True);keys=('bc_environment_document','bc_environment_plan','bc_city_document','bc_city_plan');e=load_environment(sc);city=load_city(sc)
        obj=next(o for o in sc.objects if o.get('bc_cultivation_surface')==self.pid);obj['user_note']={'typed':{'number':1,'flag':False,'value':'keep'}}
        raw=[sc.get(k) for k in keys];ids=inventory();signature=EnvironmentAdapter(sc).snapshot_signature(e.building_id)
        bpy.ops.building_creator.cultivation_edit(action='LOAD');s.cultivation_crop_height=.84;bpy.ops.building_creator.cultivation_edit(action='PREVIEW');q=cultivation._drafts[sc.as_pointer()];self.assertFalse(q['blocked'],q['report']);mesh=obj.data.as_pointer()
        with self.assertRaises((Cancelled,TransactionFailure)):
            for _ in commit_steps(sc,e,q['environment'],city,q['city'],input_validator=q['validate'],prepared_environment=q['prepared'],cancelled=lambda:obj.data.as_pointer()!=mesh):pass
        self.assertEqual(raw,[sc.get(k) for k in keys]);self.assertEqual(ids,inventory());self.assertEqual(signature,EnvironmentAdapter(sc).snapshot_signature(e.building_id));bpy.ops.building_creator.cultivation_edit(action='CANCEL')
        bpy.ops.building_creator.cultivation_edit(action='LOAD');s.cultivation_crop_height=.86;bpy.ops.building_creator.cultivation_edit(action='PREVIEW');original=EnvironmentCityAdapter.persist
        def fail(adapter,*args,**kwargs):original(adapter,*args,**kwargs);raise RuntimeError('Explicit sloped cultivation PERSIST failure')
        EnvironmentCityAdapter.persist=fail
        try:self.assertEqual({'CANCELLED'},bpy.ops.building_creator.cultivation_edit(action='APPLY'))
        finally:EnvironmentCityAdapter.persist=original
        self.assertEqual(raw,[sc.get(k) for k in keys]);self.assertEqual(ids,inventory());self.assertEqual(signature,EnvironmentAdapter(sc).snapshot_signature(e.building_id));self.assertEqual('keep',obj['user_note']['typed']['value'])
        obj.data.uv_layers.new(name='User UV');bpy.ops.building_creator.cultivation_edit(action='LOAD');s.cultivation_crop_height=.88
        self.assertEqual({'CANCELLED'},bpy.ops.building_creator.cultivation_edit(action='PREVIEW'));self.assertEqual(1,len(obj.data.uv_layers));self.assertEqual(raw,[sc.get(k) for k in keys])


if __name__=='__main__':unittest.main()
