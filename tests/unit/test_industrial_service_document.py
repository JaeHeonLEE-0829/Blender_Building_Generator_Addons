import json,math,unittest,zipfile
from array import array
from copy import deepcopy
from pathlib import Path
from building_creator.core.environment import EnvironmentDocument
from building_creator.core.city import CityDocument
from building_creator.core.contracts.generation import GenerationPlan,PlannedComponent
from building_creator.core.industrial_service import KEY,record,derived,overlap_area
from building_creator.core.industrial_clearance import KEY as USE
from building_creator.core.yards import patches
from building_creator.application.commands.yards import propose

E=Path(r'D:\BuildingCreatorDevelopment\full-goal-20261025\active-evidence\compositing-bundle')


class IndustrialServiceDocumentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        state=json.loads((E/'ui-vehicle-entry-300/state-1033.json').read_text(encoding='utf8'));cls.env=EnvironmentDocument.loads(state['raw']);cls.city=CityDocument.loads(state['city_raw']);p=json.loads(state['plan']);cls.plan=GenerationPlan(cls.env.building_id,p['input_hash'],tuple(PlannedComponent(cid,value) for cid,value in p['components']))
        cls.pid,yard,use=next((pid,y,u) for pid,p in cls.env.data['parcels'].items() for y in patches(p.get('yard')) if (u:=y.get('extensions',{}).get(USE)) is not None);cls.yid=yard['yard_id'];cls.sid=use['site_id'];cls.settings={'version':'1.0.0','entry_side':'LEFT','loading_side':'LEFT','entry_radius':8.,'loading_radius':8.,'margin':.1};cls.surface=[]
        poly=cls.env.data['parcels'][cls.pid]['polygon'];bounds=[min(v[k] for v in poly) for k in (0,1)]+[max(v[k] for v in poly) for k in (0,1)]
        for entry in cls.plan.components:
            if not entry.component['semantic'].startswith('terrain:'):continue
            g=entry.payload['geometry'];coords=array('f',[x for p in g['vertices'] for x in p]);vs=[list(coords[i:i+3]) for i in range(0,len(coords),3)]
            for f in g['faces']:
                for i in range(1,len(f)-1):
                    t=[vs[f[0]],vs[f[i]],vs[f[i+1]]];a,b,c=t
                    if (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])<=0:continue
                    if any(max(v[k] for v in t)<bounds[k] or min(v[k] for v in t)>bounds[k+2] for k in (0,1)):continue
                    cls.surface.append(t)

    def configured(self):return propose(self.env,self.city,self.pid,'LINK_SERVICE',yard_id=self.yid,service_connection=self.settings,surface_triangles=self.surface)

    def test_closed_gate_blocks_new_link_without_opening_or_mutating_source(self):
        def close(data):
            fence=next(f for f in data['fences'].values() if f.get('parcel_id')==self.pid);fence['gate']['opened']=False
        closed=self.env.edited(close);raw=closed.dumps();city_raw=self.city.dumps()
        with self.assertRaisesRegex(ValueError,'열린 대문') as error:
            propose(closed,self.city,self.pid,'LINK_SERVICE',yard_id=self.yid,service_connection=self.settings,surface_triangles=self.surface)
        self.assertIn(self.sid,str(error.exception));self.assertIn(self.yid,str(error.exception));self.assertEqual(raw,closed.dumps());self.assertEqual(city_raw,self.city.dumps())

    def test_real_existing_site_reference_new_plan_and_exact_clear(self):
        from building_creator.generators.environment import EnvironmentGenerator
        raw=self.env.dumps();q=self.configured();d=q['environment'];self.assertFalse(d.read_only);self.assertEqual('1.46.0',d.data['version']);self.assertEqual(raw,self.env.dumps());self.assertEqual(self.city.dumps(),q['city'].dumps());self.assertEqual(self.env.data['sites'],d.data['sites']);self.assertEqual(self.env.data['roads'],d.data['roads']);route=derived(d.data,self.sid);self.assertEqual(self.yid,route['yard_id']);self.assertEqual(6,len(route['segments']))
        generator=EnvironmentGenerator(_development_regions=('INDUSTRIAL',));generator.seed(self.env,self.plan);plan=generator.generate(d);self.assertEqual(set(self.plan.by_id),set(plan.by_id));changed=[e.component['semantic'] for e in plan.components if e.hash!=self.plan.by_id[e.component_id].hash];self.assertEqual(['site:'+self.sid],changed)
        cleared=propose(d,self.city,self.pid,'CLEAR_LINK',yard_id=self.yid)['environment'];rebuilt=generator.generate(cleared);self.assertEqual({e.component_id:e.hash for e in self.plan.components},{e.component_id:e.hash for e in rebuilt.components})
        before,after=self.env.to_dict(),cleared.to_dict()
        for value in (before,after):value.pop('revision');value.pop('version')
        self.assertEqual(before,after)

    def test_unknown_values_flags_stale_and_old_reader_are_preserved(self):
        q=self.configured();d=q['environment'];raw=d.dumps()
        def edit(data):
            yard=next(y for y in patches(data['parcels'][self.pid]['yard']) if y['yard_id']==self.yid);record(yard['extensions'][USE])['vendor.opaque']={'keep':[1,{'x':2}]}
        opaque=d.edited(edit);values=deepcopy(self.settings);values['entry_radius']=8.1
        next_doc=propose(opaque,self.city,self.pid,'LINK_SERVICE',yard_id=self.yid,service_connection=values,surface_triangles=self.surface)['environment'];v=next(r for pid,y,u,r in __import__('building_creator.core.industrial_service',fromlist=['records']).records(next_doc.data));self.assertEqual({'keep':[1,{'x':2}]},v['vendor.opaque'])
        with self.assertRaisesRegex(ValueError,'미지'):propose(opaque,self.city,self.pid,'CLEAR_LINK',yard_id=self.yid)
        for flag in ('locked','detached','user_modified'):
            def lock(data):
                y=next(y for y in patches(data['parcels'][self.pid]['yard']) if y['yard_id']==self.yid);record(y['extensions'][USE])[flag]=True
            locked=d.edited(lock)
            with self.assertRaisesRegex(ValueError,'잠금|수정|분리'):propose(locked,self.city,self.pid,'CLEAR_LINK',yard_id=self.yid)
        def stale(data):
            y=next(y for y in patches(data['parcels'][self.pid]['yard']) if y['yard_id']==self.yid);y['extensions'][USE]['turn_radius']+=.1
        with self.assertRaisesRegex(ValueError,'참조가 변경'):d.edited(stale)
        old={}
        with zipfile.ZipFile(Path(r'C:\blender_background_generator_addon\dist\building_creator-0.8.300.zip')) as z:exec(compile(z.read('building_creator/core/environment.py').decode('utf8'),'old300-environment','exec'),old)
        reader=old['EnvironmentDocument'].loads(raw);self.assertTrue(reader.read_only);self.assertEqual(raw,reader.dumps());self.assertEqual(raw,d.dumps())

    def test_convex_sweep_overlap_matches_generic_concave_and_corner_contacts(self):
        from building_creator.core.regions import overlap
        convex=[[0.,0.],[10.,0.],[10.,10.],[0.,10.]]
        for other in ([[1,1],[12,1],[12,3],[3,3],[3,12],[1,12]],[[10,10],[12,10],[12,12],[10,12]],[[-2,4],[2,4],[2,6],[-2,6]]):self.assertAlmostEqual(overlap(convex,other),overlap_area(convex,other),places=10)

    def test_real_captured_sample_fixed_floor_join_has_continuous_support_and_eight_percent_grade(self):
        from building_creator.generators.environment import EnvironmentGenerator
        from building_creator.core.ground_projection import GroundProjection
        q=self.configured();d=q['environment'];generator=EnvironmentGenerator(_development_regions=('INDUSTRIAL',));generator.seed(self.env,self.plan);plan=generator.generate(d);vertices=[];triangles=[];grades=[]
        for entry in plan.components:
            if entry.component['semantic'] not in ('site:'+self.sid,'yard:'+self.yid):continue
            g=entry.payload['geometry'];raw=array('f',[v for p in g['vertices'] for v in p]);vs=[list(raw[i:i+3]) for i in range(0,len(raw),3)];start=len(vertices);vertices.extend(vs)
            for f,mi in zip(g['faces'],g['face_materials']):
                if g['materials'][mi] not in ('sidewalk','retaining','rock'):continue
                for i in range(1,len(f)-1):
                    t=[f[0],f[i],f[i+1]];a,b,c=[vs[k] for k in t];nz=(b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
                    if nz<=1e-10:continue
                    triangles.append([start+k for k in t]);nx=(b[1]-a[1])*(c[2]-a[2])-(b[2]-a[2])*(c[1]-a[1]);ny=(b[2]-a[2])*(c[0]-a[0])-(b[0]-a[0])*(c[2]-a[2]);grades.append((math.hypot(nx,ny)/nz,[a,b,c]))
        self.assertLessEqual(max(g[0] for g in grades),.08,sorted(grades,key=lambda g:-g[0])[:2])
        floors=GroundProjection(vertices,triangles)
        for segment in derived(d.data,self.sid)['segments']:floors.covered(segment['clearance_polygon'])
        # New exterior triangles are entirely inside the selected parcel.
        # Unchanged old road/apron triangles outside it retain native300 proof;
        # check every newly introduced floor against this actual copied soil.
        from building_creator.core.ground_surface import mesh_height,barycentric
        source_vertices=[p for t in self.surface for p in t];soil=GroundProjection(source_vertices,[[i,i+1,i+2] for i in range(0,len(source_vertices),3)]);p=d.data['parcels'][self.pid]['polygon'];box=[min(v[k] for v in p) for k in (0,1)]+[max(v[k] for v in p) for k in (0,1)]
        for t in triangles:
            tri=[vertices[k] for k in t]
            if any(not box[0]<=p[0]<=box[2] or not box[1]<=p[1]<=box[3] for p in tri):continue
            soil.covered(tri);a=tri[0];relative=[[p[0]-a[0],p[1]-a[1],p[2]] for p in tri]
            for x,y in soil.contact_points(tri):
                weights=barycentric(x-a[0],y-a[1],*relative);self.assertIsNotNone(weights);level=sum(p[2]*w for p,w in zip(tri,weights))-.02;local=soil.local([x,y]);candidates=[t for t in soil.query((*local,*local)) if id(t) in soil.upward_ids];vs=[v for t in candidates for v in t];height=mesh_height({'vertices':vs,'triangles':[[i,i+1,i+2] for i in range(0,len(vs),3)]},*local)+soil.origin[2];gap=level-height
                self.assertGreaterEqual(gap,-.011,(tri,[x,y],gap));self.assertLessEqual(gap,.36-.021,(tri,[x,y],gap))

    def test_reading_new_road_and_gate_edge_locks_keeps_connection_but_blocks_edit(self):
        d=self.configured()['environment'];rid=d.data['sites'][self.sid]['extensions']['org.buildingcreator.access_surface']['road_id'];fid=next(k for k,f in d.data['fences'].items() if f.get('parcel_id')==self.pid)
        for kind in ('ROAD','GATE_EDGE'):
            def lock(data):
                value=data['roads'][rid] if kind=='ROAD' else next(iter(data['fences'][fid]['edges'].values()));value['locked']=True
            locked=d.edited(lock);self.assertFalse(locked.read_only);raw=locked.dumps()
            with self.assertRaisesRegex(ValueError,'잠금'):propose(locked,self.city,self.pid,'CLEAR_LINK',yard_id=self.yid)
            self.assertEqual(raw,locked.dumps())

    def test_group_independent_import_stamps_final_fence_sample_ids_only(self):
        from building_creator.application.commands.village import group_existing,capture,merge
        from building_creator.core.blueprint.model import BuildingBlueprint
        from building_creator.core.industrial_service import records,source_token
        values=json.loads((E/'service-blueprint-export-303/blueprints.json').read_text(encoding='utf8'));bps={key:BuildingBlueprint(value) for key,value in values.items()};d=self.configured()['environment'];raw=d.dumps();grouped,town,owner=group_existing(d,self.city,'Service explicit typed model',_development_regions=('INDUSTRIAL',));bundle=capture(grouped,town,owner,bps,include_connections=True);result,city,blueprints,new_owner=merge(grouped,town,bundle,[400.,0.,0.]);incoming=[(pid,y,u,v) for pid,y,u,v in records(result.data) if result.data['parcels'][pid]['owner_id']==new_owner];self.assertEqual(1,len(incoming));pid,y,u,v=incoming[0];self.assertNotEqual(self.sid,u['site_id']);self.assertEqual(v['source_token'],source_token(result.data,pid,y,u));original=next(records(d.data));self.assertEqual(original[2]['asset_binding'],u['asset_binding']);self.assertEqual(original[3]['surface'],v['surface']);self.assertEqual(raw,d.dumps())


if __name__=='__main__':unittest.main()
