"""Private native scatter edits and six-parcel auto-layout/individual-edit workflow."""
from pathlib import Path
import sys,time,unittest
from copy import deepcopy
from threading import Event
from unittest.mock import patch
from types import SimpleNamespace
R=Path(__file__).resolve().parents[2];sys.path[:0]=[str(R/'src'),str(R/'tests/integration')]
import bpy
from test_parcel_layout import LayoutIntegrationTests
from test_ground_modes import drain,inventory
from building_creator.blender import runtime,vegetation_runtime as vr
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter
from building_creator.blender.adapters.city import load_city,root_for
from building_creator.blender.adapters.execution import load_blueprint,load_plan
from building_creator.blender.village_runtime import commit_steps
from building_creator.blender.persistence import presets
from building_creator.application.commands.village import group_existing
from building_creator.application.commands.road_frontage import propose as frontage
from building_creator.application.commands.designs import capture_preset
from building_creator.core.city import CityDocument
from building_creator.core.values import new_id,digest
from building_creator.core.vegetation import KEY,rows,metadata
from building_creator.generators.environment import hillside
from building_creator.profiles.authoring import create_blueprint

class VegetationIntegrationTests(LayoutIntegrationTests):
    def tearDown(self):
        from building_creator.operators.vegetation import cancel_all
        cancel_all();super().tearDown()
    def setup_workflow(self):
        e=hillside(size=120,road=False);g=next(iter(e.data['grounds']));e=e.edited(lambda d:d['grounds'][g].update(slope=[0,0],amplitude=0))
        e,c,v=group_existing(e,CityDocument(),'식생과 필지 통합 표본',pivot=[0,0,0]);r=next(iter(e.data['regions']));road=new_id('road')
        e=e.edited(lambda d:d['roads'].__setitem__(road,{'ground_id':g,'owner_id':v,'frame_id':d['grounds'][g]['frame_id'],'points':[[-56,0,.06],[56,0,.06]],'width':4,'sidewalk':1}))
        e,c,report=frontage(e,c,r,road,width=16,depth=24,offset=3,count=6,gap=2)
        self.assertFalse(any(x['reasons'] for x in report))
        with runtime.MutationGuard():drain(commit_steps(self.scene,None,e,None,c))
        s=self.scene.bc_environment;s.veg_ground_id=g;s.veg_radius=14;s.veg_action='REMOVE'
        self.centers=[[x,y,0] for x in (-45,-27,-9,9,27,45) for y in (16,3)];self.gid=g
        self.paths=[]
        for i,(width,floors) in enumerate(((6,1),(7,2),(8,2))):
            bp=create_blueprint('HOUSE',parameters={'site.width':width,'site.depth':5,'building.floor_count':floors,'facade.bays':1,'vegetation.count':0})
            path=presets.save(capture_preset(bp,('작은 단층 주택','두 층 주택','넓은 두 층 주택')[i]));stable=path.with_name(f'fixture-house-{i}.json');path.rename(stable);self.paths.append(stable)
        from building_creator.blender.parcel_layout import add_presets
        add_presets(self.scene,[{'key':'preset:'+p.name,'path':str(p),'name':presets.read(p)['name']} for p in self.paths]);bpy.ops.building_creator.parcel_layout_selection(action='ALL')
        return e,c,g,v
    def veg_publish(self,p,**kwargs):
        with runtime.MutationGuard():return drain(commit_steps(self.scene,load_environment(self.scene),p['environment'],load_city(self.scene),p['city'],input_validator=p['validate'],**kwargs))
    def test_vegetation_native_preview_cancel_confirm_exact_unaffected_variants(self):
        e,c,g,v=self.setup_workflow();before=self.state();ids=inventory();self.scene.cursor.location=self.centers[0]
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.vegetation(action='PREVIEW'));self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.vegetation(action='CANCEL'));self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
        from building_creator.operators.vegetation import _drafts
        bpy.ops.building_creator.vegetation(action='PREVIEW');p=_drafts[self.scene.as_pointer()];expected=p['environment'].data['vegetation'][g]['frozen_points']
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.vegetation(action='APPLY'),self.scene.bc_environment.message);actual=load_environment(self.scene);self.assertEqual(expected,actual.data['vegetation'][g]['frozen_points'])
        removed=set(p['report']['removed']);old=dict((p[6],(k,p)) for k,p in rows(e.data['vegetation'][g]));new=dict((p[6],(k,p)) for k,p in rows(actual.data['vegetation'][g]))
        self.assertTrue(removed)
        for key,p in old.items():
            if key not in removed:self.assertEqual(p,new[key])
        for k in ('grounds','roads','sites','parcels'):self.assertEqual(e.data[k],actual.data[k])
        self.auto_health()
    def test_vegetation_fail_cancel_after_native_write_persist_resources_raw_exact(self):
        self.setup_workflow();p=vr.proposal(self.scene,self.centers);old=self.state();ids=inventory();physical=self.physical()
        for phase in ('BEFORE','PRECOMMIT'):
            def fault(at):
                if at==phase:raise RuntimeError('Injected '+phase)
            with self.assertRaises(Exception):self.veg_publish(p,fault=fault)
            self.assertEqual(old,self.state());self.assertEqual(ids,inventory());self.assertEqual(physical,self.physical())
        apply=EnvironmentAdapter.apply;stop=Event()
        def changed(adapter,change,context):
            value=apply(adapter,change,context)
            if change.after and change.after.geometry_value('kind')=='ENV_SCATTER':stop.set()
            return value
        with patch.object(EnvironmentAdapter,'apply',changed),self.assertRaises(Exception):self.veg_publish(p,cancelled=stop.is_set)
        self.assertTrue(stop.is_set());self.assertEqual(old,self.state());self.assertEqual(ids,inventory());self.assertEqual(physical,self.physical())
        persist=EnvironmentAdapter.persist
        def wrong(adapter,*args):persist(adapter,*args);raise RuntimeError('Injected persist')
        with patch.object(EnvironmentAdapter,'persist',wrong),self.assertRaises(Exception):self.veg_publish(p)
        self.assertEqual(old,self.state());self.assertEqual(ids,inventory());self.assertEqual(physical,self.physical());self.auto_health()
    def test_vegetation_actual_point_lock_direct_edit_unknown_attribute_and_stale_settings_block(self):
        self.setup_workflow();obj=next(o for o in self.scene.objects if o.name.startswith('scatter:'));old=self.state()
        for flag in ('bc_locked','bc_detached'):
            obj[flag]=True
            with self.assertRaises(ValueError):vr.proposal(self.scene,self.centers)
            del obj[flag]
        a=obj.data.attributes.new('user_weight','FLOAT','POINT')
        with self.assertRaisesRegex(ValueError,'사용자 속성'):vr.proposal(self.scene,self.centers)
        obj.data.attributes.remove(a);obj.data.vertices[0].co.x+=.1;self.scene.view_layers[0].update()
        with self.assertRaises(ValueError):vr.proposal(self.scene,self.centers)
        self.assertEqual(old,self.state())
    def test_vegetation_wrong_realized_point_and_variant_roll_back(self):
        self.setup_workflow();p=vr.proposal(self.scene,self.centers);old=self.state();ids=inventory();apply=EnvironmentAdapter.apply
        def wrong(adapter,change,context):
            result=apply(adapter,change,context)
            if change.after and change.after.geometry_value('kind')=='ENV_SCATTER':
                obj=next(o for o in self.scene.objects if o.get('bc_environment_component')==change.component_id)
                if obj.data.vertices:obj.data.vertices[0].co.x+=.25
            return result
        with patch.object(EnvironmentAdapter,'apply',wrong),self.assertRaisesRegex(Exception,'계획'):self.veg_publish(p)
        self.assertEqual(old,self.state());self.assertEqual(ids,inventory());self.auto_health()
    def test_vegetation_add_replace_manual_edit_protected_and_exclusion_records(self):
        e,c,g,v=self.setup_workflow();s=self.scene.bc_environment;s.veg_radius=5;s.veg_action='ADD';s.veg_spacing=3
        p=vr.proposal(self.scene,[[0,-25,0]]);self.veg_publish(p);self.assertTrue(p['report']['added'])
        key=p['report']['added'][0];s.veg_selected=key
        p=vr.proposal(self.scene,[[0,-25,0]],'LOCK',entity_id=key);self.veg_publish(p)
        s.veg_action='REPLACE';s.veg_kind='ROCK';p=vr.proposal(self.scene,[[0,-25,0]]);self.assertIn(key,p['report']['protected']);self.veg_publish(p)
        p=vr.proposal(self.scene,[[0,-25,0]],'UNLOCK',entity_id=key);self.veg_publish(p)
        vr.pick(self.scene,[0,-25,0]);key=s.veg_selected;s.veg_scale=1.5;p=vr.proposal(self.scene,[[0,-25,0]],'EDIT',entity_id=key);self.veg_publish(p)
        s.veg_action='REMOVE';p=vr.proposal(self.scene,[[0,-25,0]]);self.assertIn(key,p['report']['protected']);self.veg_publish(p)
        d=load_environment(self.scene);self.assertTrue(metadata(d.data['vegetation'][g])['exclusion_discs']);self.assertTrue(metadata(d.data['vegetation'][g])['entities'][key]['user_modified']);self.auto_health()
    def test_vegetation_six_parcel_workflow_and_real_individual_geometry_edit(self):
        e,c,g,v=self.setup_workflow();p=self.auto_proposal();self.assertTrue(p['blocked']);self.assertTrue(any('식생' in reason for row in p['report'] for reason in row['reasons']))
        p=vr.proposal(self.scene,self.centers);self.veg_publish(p);p=self.auto_proposal();self.assertFalse(p['blocked'],p['report']);self.auto_publish(p);self.auto_health()
        c=load_city(self.scene);self.assertEqual(6,len(c.data['placements']));self.assertGreaterEqual(len(c.data['designs']),2)
        from building_creator.operators.city_jobs import _active as city_jobs
        from building_creator.operators.jobs import _active as jobs
        pid=next(iter(c.data['placements']));bid=c.data['placements'][pid]['design_id'];obj=root_for(self.scene,pid);obj.select_set(True);self.scene.view_layers[0].objects.active=obj
        before={k:load_blueprint(k).hash for k in c.data['designs']};positions=deepcopy(c.data['placements'])
        self.assertEqual({'RUNNING_MODAL'},bpy.ops.building_creator.city_edit(scope='ONE'));deadline=time.monotonic()+60
        while city_jobs:
            op=next(iter(city_jobs));op.modal(bpy.context,SimpleNamespace(type='TIMER',timer=op._timer));time.sleep(.001)
            if time.monotonic()>deadline:raise TimeoutError('Fork')
        fresh=load_city(self.scene).data['placements'][pid]['design_id'];self.assertNotEqual(bid,fresh,self.scene.bc_city.message)
        old_plan=load_plan(fresh).hash;self.scene.bc_settings.floors+=1
        self.assertEqual({'RUNNING_MODAL'},bpy.ops.building_creator.generate())
        while jobs:
            op=next(iter(jobs));op.modal(bpy.context,SimpleNamespace(type='TIMER',timer=op._timer));time.sleep(.001)
            if time.monotonic()>deadline:raise TimeoutError('Individual building update')
        self.assertNotEqual(old_plan,load_plan(fresh).hash,self.scene.bc_settings.job_status)
        for k,value in before.items():self.assertEqual(value,load_blueprint(k).hash)
        for key,value in positions.items():
            now=load_city(self.scene).data['placements'][key];self.assertEqual(value['position'],now['position']);self.assertEqual(value['site_id'],now['site_id'])
        self.auto_health()

if __name__=='__main__':
    suite=unittest.TestSuite(VegetationIntegrationTests(n) for n in unittest.defaultTestLoader.getTestCaseNames(VegetationIntegrationTests) if n.startswith('test_vegetation_'))
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():raise RuntimeError('Vegetation workflow integration')
