from copy import deepcopy
from threading import Event
from unittest.mock import patch
import bpy
from test_yard_topology_native import YardTopologyNative
from test_ground_modes import inventory
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter,facts
from building_creator.blender.adapters.city import load_city
from building_creator.blender.parcel_runtime import proposal,preview
from building_creator.core.yards import patches
from building_creator.core.values import digest
from building_creator.application.services.transaction import TransactionFailure

class YardCutNative(YardTopologyNative):
    def test_actual_planar_slope_split_posts_share_identical_cap_heights(self):
        from building_creator.generators.environment import hillside
        from building_creator.core.city import CityDocument
        from building_creator.application.commands.village import group_existing
        from building_creator.application.commands.parcels import edit
        from building_creator.blender.fence_runtime import proposal as fence_proposal
        from building_creator.core.fence_seams import joins,plane,distance
        from building_creator.core.fence_topology import semantic
        from building_creator.core.fences import layout
        e=hillside(size=32,road=False);g=next(iter(e.data['grounds']))
        e=e.edited(lambda d:(d['vegetation'].clear(),d['grounds'][g].update(slope=[.03,.04],amplitude=0)))
        e,c,v=group_existing(e,CityDocument(),'Explicit sloping seam fixture',pivot=[0,0,0]);r=next(iter(e.data['regions']))
        e,c,rep=edit(e,c,r,None,'CREATE',kind='POLYGON',points=[[-12,-10],[12,-10],[12,10],[-12,10]]);pid=rep[0]['parcel_id'];self.publish({'environment':e,'city':c})
        s=self.scene.bc_environment;s.fence_parcel_id=pid;s.fence_action='CREATE';s.fence_gate='NONE';s.fence_omitted=False
        q=fence_proposal(self.scene);self.assertFalse(q['blocked'],q['report']);self.publish(q)
        s.region_selection_id=r;s.parcel_selection_id=pid;s.parcel_operation='SPLIT';s.parcel_cut_edge_a=2;s.parcel_cut_t_a=10.375/20;s.parcel_cut_edge_b=4;s.parcel_cut_t_b=9.625/20
        q=proposal(self.scene);self.publish_prepared(q);self.health();d=load_environment(self.scene);plan=load_environment_plan(self.scene);entries={v.component['semantic']:v for v in plan.components};caps={}
        for fid,f in d.data['fences'].items():
            for part in layout(d.data,f):
                if 'seam_point_id' not in part:continue
                key=part['seam_point_id'];entry=entries[semantic(f,part)];obj=next(o for o in self.scene.objects if o.get('bc_environment_component')==entry.component_id);clip=plane(d.data,f,key)
                z=[v.co.z for v in obj.data.vertices if abs(distance(clip,v.co))<1e-5];self.assertTrue(z);caps[fid,key]=[min(z),max(z)]
        self.assertEqual(4,len(caps))
        for fid,f in d.data['fences'].items():
            for key,j in joins(f).items():
                self.assertLessEqual(max(abs(a-b) for a,b in zip(caps[fid,key],caps[j['other_fence_id'],j['other_point_id']])),1e-6)

    def cut_fixture(self):
        pid,sid=self.yard_fixture();e=load_environment(self.scene)
        def clean(d):d['parcels'][pid]['yard'].pop('future');d['parcels'][pid]['yard']['extensions']={}
        self.publish({'environment':e.edited(clean),'city':load_city(self.scene)})
        e=load_environment(self.scene);p=e.data['parcels'][pid];y=p['yard'];level=sum(v[1] for v in y['polygon'])/len(y['polygon']);edges=[]
        for i,(a,b) in enumerate(zip(p['polygon'],p['polygon'][1:]+p['polygon'][:1])):
            if min(a[1],b[1])<level<max(a[1],b[1]):edges.append((i+1,(level-a[1])/(b[1]-a[1])))
        self.assertEqual(2,len(edges));s=self.scene.bc_environment;(s.parcel_cut_edge_a,s.parcel_cut_t_a),(s.parcel_cut_edge_b,s.parcel_cut_t_b)=edges
        return pid,sid,deepcopy(y)

    def test_actual_cut_surface_geometry_ids_native_contacts_and_existing_house_fence(self):
        pid,sid,old=self.cut_fixture();e=load_environment(self.scene);site=deepcopy(e.data['sites'][sid]);city=self.scene['bc_city_document']
        q=proposal(self.scene);changes=q['report'][0]['yard_changes'];self.assertEqual(2,len(changes));self.assertTrue(all(v['clipped_captured_surface'] for v in changes));preview(self.scene,q)
        self.publish_prepared(q);self.health();d=load_environment(self.scene);values=[v for p in d.data['parcels'].values() for v in patches(p.get('yard'))]
        self.assertEqual(2,len(values));self.assertEqual(1,sum(v['yard_id']==old['yard_id'] for v in values));self.assertEqual(city,self.scene['bc_city_document']);self.assertEqual(site,d.data['sites'][sid])
        from building_creator.core.fence_seams import joins,plane,distance
        from building_creator.core.fences import layout,offset_ring
        plan=load_environment_plan(self.scene);by_semantic={v.component['semantic']:v for v in plan.components}
        from building_creator.core.fence_topology import semantic
        self.assertEqual(4,sum(len(joins(f)) for f in d.data['fences'].values()))
        for f in d.data['fences'].values():
            parcel=d.data['parcels'][f['parcel_id']]
            for point_id in joins(f):
                endpoint=offset_ring(parcel,f)[0][parcel['point_ids'].index(point_id)]
                part=next(v for v in layout(d.data,f) if v['role']=='END' and sum((endpoint[i]-(v['a'][i]+v['b'][i])/2)**2 for i in (0,1))<1e-12)
                entry=by_semantic[semantic(f,part)];obj=next(o for o in self.scene.objects if o.get('bc_environment_component')==entry.component_id)
                clip=plane(d.data,f,point_id);positions=[list(v.co) for v in obj.data.vertices]
                self.assertTrue(all(distance(clip,v)>=-1e-5 for v in positions))
                # A real closed cap reaches the common seam, rather than a
                # self-consistent plan/signature accepting an open 0.37m gap.
                self.assertTrue(any(all(abs(distance(clip,positions[i]))<1e-5 for i in face.vertices) for face in obj.data.polygons))
        self.assertEqual(set(old['point_ids']),set(old['point_ids'])&{k for v in values for k in v['point_ids']})
        for value in values:
            obj=self.yard_object(value['yard_id']);self.assertEqual(digest(facts(obj)),obj['bc_environment_realized'])
            self.assertEqual(old['material'],value['material']);self.assertEqual(1,sum(o.get('bc_environment_component')==obj['bc_environment_component'] for o in self.scene.objects))

    def test_actual_partial_geometry_material_failures_and_post_mesh_cancel_restore_all(self):
        pid,sid,old=self.cut_fixture();q=proposal(self.scene);wrong=bpy.data.materials.new('Explicit yard cut wrong material fixture')
        before=self.state();resources=inventory();native={o.as_pointer():facts(o) for o in self.scene.objects};apply=EnvironmentAdapter.apply
        try:
            for kind in ('geometry','material'):
                touched=[]
                def broken(adapter,change,context):
                    value=apply(adapter,change,context)
                    if change.after and change.after.component['semantic'].startswith('yard:'):
                        obj=next(o for o in adapter.objects(adapter.owner) if o.get('bc_environment_component')==change.component_id and o not in adapter.pending_delete)
                        if kind=='geometry':obj.data.vertices[0].co.z+=.015;obj.data.update()
                        else:obj.data.materials[0]=wrong
                        # A self-consistent native signature must not conceal
                        # an actual realization that differs from the plan.
                        obj['bc_environment_realized']=digest(facts(obj));touched.append(kind)
                    return value
                with patch.object(EnvironmentAdapter,'apply',broken),self.assertRaisesRegex(TransactionFailure,'마당 절단 결과'):self.publish_prepared(q)
                self.assertTrue(touched);self.assertEqual(before,self.state());self.assertEqual(resources,inventory());self.assertEqual(native,{o.as_pointer():facts(o) for o in self.scene.objects})
            stop=Event();touched=[]
            def cancelled(adapter,change,context):
                value=apply(adapter,change,context)
                if change.after and change.after.component['semantic'].startswith('yard:'):touched.append(change.component_id);stop.set()
                return value
            with patch.object(EnvironmentAdapter,'apply',cancelled),self.assertRaises(Exception):self.publish_prepared(q,cancelled=stop.is_set)
            self.assertTrue(touched);self.assertEqual(before,self.state());self.assertEqual(resources,inventory());self.assertEqual(native,{o.as_pointer():facts(o) for o in self.scene.objects});self.health()
        finally:bpy.data.materials.remove(wrong)

    def test_late_actual_source_lock_blocks_cut_and_preserves_user_flag(self):
        pid,sid,old=self.cut_fixture();q=proposal(self.scene);before=self.state();obj=self.yard_object(old['yard_id']);obj['bc_locked']=True
        try:
            with self.assertRaises(ValueError):self.publish_prepared(q)
            self.assertTrue(obj['bc_locked']);self.assertEqual(before,self.state())
        finally:del obj['bc_locked']
        self.health()

    def test_actual_source_uv_and_unknown_vertex_layers_are_not_discarded_by_cut(self):
        pid,sid,old=self.cut_fixture();obj=self.yard_object(old['yard_id']);before=self.state()
        layer=obj.data.uv_layers.new(name='Explicit user UV fixture')
        try:
            with self.assertRaises(ValueError):proposal(self.scene)
            self.assertIn(layer.name,obj.data.uv_layers);self.assertEqual(before,self.state())
        finally:obj.data.uv_layers.remove(layer)
        attr=obj.data.attributes.new('explicit_user_vertex_fixture','FLOAT','POINT');attr.data[0].value=.125
        try:
            with self.assertRaises(ValueError):proposal(self.scene)
            self.assertEqual(.125,attr.data[0].value);self.assertEqual(before,self.state())
        finally:obj.data.attributes.remove(attr)
        self.health()
