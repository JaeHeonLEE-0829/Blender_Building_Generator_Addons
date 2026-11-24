"""Private Blender scenes for authoritative polygons and native boundary objects."""
from pathlib import Path
import sys,unittest
from copy import deepcopy
from unittest.mock import patch
from threading import Event
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'tests/integration')]
from test_ground_modes import GroundModesIntegrationTests,inventory
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter
from building_creator.blender.adapters.city import load_city
from building_creator.blender.ground_sources import source_evidence
from building_creator.blender.region_runtime import proposal
from building_creator.application.commands.regions import edit
from building_creator.core.values import new_id
from building_creator.core.regions import cluster,world
from building_creator.validation.reconciliation import reconcile
import bpy

class RegionIntegrationTests(GroundModesIntegrationTests):
    def setup_regions(self):
        env,city,v,bps=self.village(buildings=True);a=next(iter(env.data['regions']));b=new_id('region')
        def split(d):
            d['regions'][a].update(bounds=[-16,-16,0,16],name='West')
            d['regions'][b]={**deepcopy(d['regions'][a]),'bounds':[0,-16,16,16],'name':'East'}
        env=env.edited(split);self.publish({'environment':env,'city':city})
        return env,city,a,b,v
    def apply_edit(self,a,op,i,position=None,target=None,include=True):
        p=proposal(self.scene,a,op,i,position,target,.5,include);self.publish(p);return p
    def share(self,a,b):
        for i in (1,2):self.apply_edit(a,'SNAP',i,target=b)
    def pointers(self):return {o.as_pointer():o.data.as_pointer() if o.data else None for o in self.scene.objects if not o.get('bc_region_boundary')}

    def test_region_actual_shared_objects_keep_terrain_buildings_and_foliage(self):
        env,city,a,b,v=self.setup_regions();pointers=self.pointers();raw=city.dumps();self.share(a,b)
        p=self.apply_edit(a,'ADD',1,[0,0]);env=p['environment'];pid=env.data['regions'][a]['point_ids'][2];members=cluster(env.data,(a,pid))
        self.apply_edit(a,'MOVE',2,[2,0]);env=load_environment(self.scene)
        self.assertTrue(all(world(env.data,*m)==[2,0] for m in members));self.assertEqual(pointers,self.pointers());self.assertEqual(raw,load_city(self.scene).dumps())
        markers=[o for o in self.scene.objects if o.get('bc_region_boundary')];self.assertEqual(2,len(markers));self.assertTrue(all(o.hide_render for o in markers))
        self.assertTrue(any(abs(v.co.x-2)<1e-7 and abs(v.co.y)<1e-7 for o in markers for v in o.data.vertices))
        self.assertEqual([],reconcile(load_environment_plan(self.scene),EnvironmentAdapter(self.scene).bindings(env.building_id)))
        self.apply_edit(a,'DELETE',2);self.assertEqual(4,len(load_environment(self.scene).data['regions'][b]['polygon']))
        for category in ('grounds','roads','sites','strokes','vegetation'):self.assertEqual(p['environment'].data[category],env.data[category])

    def test_region_failure_and_cancel_after_actual_boundary_write_restore_raw_and_resources(self):
        env,city,a,b,v=self.setup_regions();self.share(a,b);p=proposal(self.scene,a,'ADD',1,[0,0],None,.5,True)
        before=self.state();ids=inventory();pointers={o.as_pointer():o.data.as_pointer() for o in self.scene.objects if o.type=='MESH'}
        for stage in ('BEFORE','PRECOMMIT'):
            def fault(at):
                if at==stage:raise RuntimeError('Injected '+stage)
            with self.assertRaises(Exception):self.publish(p,fault=fault)
            self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
        apply=EnvironmentAdapter.apply;stop=Event()
        def changed(adapter,change,context):
            r=apply(adapter,change,context)
            if change.component_id in p['environment'].data['regions']:raise AssertionError('Component identity cannot be a region identity')
            if change.after and change.after.component['semantic'].startswith('region:'):stop.set()
            return r
        with patch.object(EnvironmentAdapter,'apply',changed),self.assertRaises(Exception):self.publish(p,cancelled=stop.is_set)
        self.assertTrue(stop.is_set());self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
        persist=EnvironmentAdapter.persist
        def persisted(adapter,*args):persist(adapter,*args);raise RuntimeError('Injected after persistence')
        with patch.object(EnvironmentAdapter,'persist',persisted),self.assertRaises(Exception):self.publish(p)
        self.assertEqual(before,self.state());self.assertEqual(ids,inventory());self.assertEqual(pointers,{o.as_pointer():o.data.as_pointer() for o in self.scene.objects if o.type=='MESH'})

    def test_region_native_preview_cancel_changed_input_and_confirm(self):
        env,city,a,b,v=self.setup_regions();s=self.scene.bc_environment;s.region=a;s.region_operation='ADD';s.region_index=1;s.region_position=(-8,-16)
        before=self.state();ids=inventory()
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.region_boundary(action='PREVIEW'));self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.region_boundary(action='CANCEL'));self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
        bpy.ops.building_creator.region_boundary(action='PREVIEW');s.region_position=(-9,-16)
        self.assertEqual({'CANCELLED'},bpy.ops.building_creator.region_boundary(action='APPLY'));self.assertEqual(before,self.state())
        bpy.ops.building_creator.region_boundary(action='PREVIEW');self.assertEqual({'FINISHED'},bpy.ops.building_creator.region_boundary(action='APPLY'))
        self.assertEqual(5,len(load_environment(self.scene).data['regions'][a]['polygon']))

    def test_region_locks_and_unaccepted_actual_marker_edit_block(self):
        env,city,a,b,v=self.setup_regions();self.share(a,b);obj=next(o for o in self.scene.objects if o.name.startswith('region:'+a))
        for key in ('bc_locked','bc_detached'):
            obj[key]=True;before=self.state();ids=inventory()
            with self.assertRaises(Exception):self.apply_edit(a,'MOVE',1,[1,-15])
            self.assertEqual(before,self.state());self.assertEqual(ids,inventory());del obj[key]
        obj.data.vertices[0].co.x+=.1;self.scene.view_layers[0].update();before=self.state()
        with self.assertRaises(Exception):self.apply_edit(a,'MOVE',1,[1,-15])
        self.assertEqual(before,self.state())

    def test_region_external_source_is_readonly(self):
        from building_creator.blender.ground_runtime import link_proposal
        env,city,a,b,v=self.setup_regions();source=self.source(x=0);original=source_evidence(self.scene,source)
        desired,town,bindings=link_proposal(self.scene,env,city,v,source);self.publish({'environment':desired,'city':town},external_bindings=bindings)
        self.apply_edit(a,'ADD',0,[-8,-16]);self.assertEqual(original,source_evidence(self.scene,source))

    def test_region_display_override_is_not_reset_by_geometry_publication(self):
        env,city,a,b,v=self.setup_regions();self.apply_edit(a,'ADD',0,[-8,-16])
        obj=next(o for o in self.scene.objects if o.name.startswith('region:'+a))
        obj.show_in_front=False
        self.apply_edit(a,'MOVE',1,[-7,-15]);self.assertFalse(obj.show_in_front)

    def test_region_copy_hole_is_blocked_without_replacement_or_ids(self):
        env,city,a,b,v=self.setup_regions();source=self.source(x=0,hole=True);copied,target=self.copy(source,offset=(0,0,0))
        env=load_environment(self.scene);gid=copied['ground_id'];frame=env.data['grounds'][gid]['frame_id']
        env=env.edited(lambda d:d['regions'][a].update(ground_id=gid,owner_id=env.building_id,frame_id=frame))
        self.publish({'environment':env,'city':load_city(self.scene)});before=self.state();ids=inventory()
        with self.assertRaisesRegex(ValueError,'빈 공간'):proposal(self.scene,a,'ADD',0,[-8,-16],None,.5,False)
        self.assertEqual(before,self.state());self.assertEqual(ids,inventory())

    def test_region_shared_cross_owner_requires_explicit_neighbors_and_reports_both(self):
        from building_creator.core.ground_surface import refresh_links
        env,city,a,b,v=self.setup_regions();vid=new_id('vlg');fid=new_id('frame');gid=new_id('gnd');target=env.data['regions'][a]['ground_id']
        def other(d):
            d['version']='1.2.0';d['frames'][fid]={'origin':[20,0,0],'yaw':0,'owner_id':vid}
            d['villages'][vid]={'name':'B','frame_id':fid,'seed':42,'expression':'ANIME','resource_version':4,'extensions':{}}
            base=deepcopy(d['grounds'][target]);d['grounds'][gid]={**base,'kind':'LINK','bounds':[-36,-16,-4,16],'owner_id':vid,'frame_id':fid,'target_ground_id':target,'surface_evidence':'pending','template':base}
            d['regions'][b].update(owner_id=vid,frame_id=fid,ground_id=gid,bounds=[-20,-16,-4,16])
        env=refresh_links(env.edited(other));self.publish({'environment':env,'city':city})
        with self.assertRaisesRegex(ValueError,'이웃'):self.apply_edit(a,'SNAP',1,target=b,include=False)
        p=self.apply_edit(a,'SNAP',1,target=b);self.assertEqual({v,vid},{r['owner_id'] for r in p['report']})
        self.apply_edit(a,'MOVE',1,[1,-15]);env=load_environment(self.scene)
        pid=env.data['regions'][a]['point_ids'][1];members=cluster(env.data,(a,pid));self.assertEqual(2,len(members))
        self.assertTrue(all(world(env.data,*m)==[1,-15] for m in members))

if __name__=='__main__':
    suite=unittest.TestSuite(RegionIntegrationTests(n) for n in dir(RegionIntegrationTests) if n.startswith('test_region_'))
    if not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful():raise RuntimeError('Region integration failed')
