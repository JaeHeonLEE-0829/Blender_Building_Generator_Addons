"""Brush protection follows physical ground and explicit frames, not alias IDs."""
from copy import deepcopy
import unittest

from test_intervillage_roads import specimen
from building_creator.application.commands.vegetation import stroke
from building_creator.core.vegetation import config, placement_reason, rows, freeze
from building_creator.core.frames import point
from building_creator.core.values import new_id
from building_creator.generators.environment import EnvironmentGenerator


class SharedGroundVegetationTests(unittest.TestCase):
    def fixture(self):
        e,c,region,road,*_=specimen()
        return e,c,e.data['regions'][region]['ground_id'],e.data['roads'][road]['ground_id']

    def apply(self,e,c,g,centers,**options):
        return stroke(e,c,g,EnvironmentGenerator().generate(e),centers,'ADD',
                      {'kind':'GRASS','scale':.1,'scale_jitter':0,'spacing':1.,**options},lambda x,y:0)

    def test_scene_root_brush_cannot_paint_over_alias_owned_road(self):
        e,c,g,alias=self.fixture();raw=e.dumps()
        reason=placement_reason(e.data,g,[0,-8],lambda x,y:0,config({'kind':'GRASS','scale':.1}))
        self.assertIsNotNone(reason)
        self.assertIn('도로',reason)
        q=self.apply(e,c,g,[[0,-8,0]],radius=1)
        self.assertFalse(q['report']['added']);self.assertTrue(q['report']['skipped'])
        self.assertEqual(raw,e.dumps())

    def test_existing_alias_plant_spacing_is_preserved_by_root_brush(self):
        e,c,g,alias=self.fixture();first=self.apply(e,c,g,[[0,9,0]],radius=1.5)
        candidates=[p for _,p in rows(first['environment'].data['vegetation'][g])]
        self.assertTrue(candidates);selected=candidates[0];frame=e.data['frames'][e.data['grounds'][alias]['frame_id']]
        local=point(frame,selected[:3],inverse=True)
        source={**deepcopy(e.data['vegetation'][alias]),'frozen_points':{'GRASS':[[*local,.3,.7,2,'protected-other-village']]}}
        source=freeze(source,source['frozen_points']);source['extensions']['org.buildingcreator.vegetation_edit']['entities']['protected-other-village']={'locked':True,'future':{'keep':[1,2]}}
        e=e.edited(lambda d:d['vegetation'].__setitem__(alias,source));raw=e.dumps()
        q=self.apply(e,c,g,[[0,9,0]],radius=1.5)
        self.assertLess(len(q['report']['added']),len(first['report']['added']))
        self.assertEqual(source,q['environment'].data['vegetation'][alias]);self.assertEqual(raw,e.dumps())

    def test_rotated_other_owner_site_access_and_road_project_to_target_frame(self):
        import math
        e,c,g,alias=self.fixture();road=next(r for r in e.data['roads'].values() if r['ground_id']!=alias)
        site=new_id('site')
        def add(d):
            d['frames'][road['frame_id']].update(origin=[70,-16,2],yaw=math.pi)
            d['sites'][site]={'ground_id':road['ground_id'],'frame_id':road['frame_id'],'owner_id':road['owner_id'],
                            'polygon':[[-2,10],[2,10],[2,14],[-2,14]],'height':0,'margin':0,'access':[[0,4,0],[0,10,0]],'extensions':{'future':17}}
        e=e.edited(add);raw=e.dumps();frame=e.data['frames'][road['frame_id']]
        for xy,label in [([0,-8],'도로'),([0,12],'대지'),([0,7],'진입로')]:
            with self.subTest(label=label):
                world=point(frame,xy)
                reason=placement_reason(e.data,g,world,lambda x,y:0,config({'kind':'GRASS','scale':.1}))
                self.assertIn(label,reason)
        self.assertEqual(raw,e.dumps())

    def test_other_alias_removal_exclusion_and_world_altitude_preserved(self):
        e,c,g,alias=self.fixture();settings=freeze(e.data['vegetation'][alias],{})
        settings['extensions']['org.buildingcreator.vegetation_edit']['exclusion_discs']=[{'center':[0,9],'radius':3,'future':{'keep':17}}]
        e=e.edited(lambda d:d['vegetation'].__setitem__(alias,settings));raw=e.dumps()
        q=self.apply(e,c,g,[[0,9,0]],radius=1);self.assertFalse(q['report']['added'])
        self.assertTrue(any(alias in key for key in q['report']['skipped']))
        self.assertEqual(settings,q['environment'].data['vegetation'][alias]);self.assertEqual(raw,e.dumps())
        frame=e.data['grounds'][g]['frame_id'];e=e.edited(lambda d:d['frames'][frame]['origin'].__setitem__(2,100))
        self.assertEqual('고도 제외',placement_reason(e.data,g,[20,20],lambda x,y:0,config({'height_max':90})))

    def test_different_ground_is_not_guessed_and_missing_frame_does_not_fallback(self):
        e,c,g,alias=self.fixture();d=e.to_dict();other=new_id('gnd');sid=new_id('site')
        d['grounds'][other]=deepcopy(d['grounds'][g]);frame=d['grounds'][g]['frame_id']
        d['sites'][sid]={'ground_id':other,'frame_id':frame,'polygon':[[-2,7],[2,7],[2,11],[-2,11]],'access':[]}
        self.assertIsNone(placement_reason(d,g,[0,9],lambda x,y:0,config({})))
        d['sites'][sid]['ground_id']=g;d['sites'][sid]['frame_id']='missing-frame'
        with self.assertRaisesRegex(ValueError,'좌표계'):placement_reason(d,g,[0,9],lambda x,y:0,config({}))

    def test_existing_fence_facility_and_paving_clearance_reused(self):
        from test_shared_fences import fixture,create
        from building_creator.application.commands.yards import propose as yard
        from building_creator.application.commands.facilities import propose as facility
        from building_creator.core.fences import layout
        e,c,ids=fixture();q=create(e,c,ids);self.assertFalse(q['blocked'],q['report']);e=q['environment'];fid=q['report']['fence_id'];g=e.data['parcels'][ids[0]]['ground_id']
        part=next(p for p in layout(e.data,e.data['fences'][fid]) if p['role']=='PANEL');xy=[(part['a'][i]+part['b'][i])/2 for i in (0,1)]
        self.assertIn(fid,placement_reason(e.data,g,xy,lambda x,y:0,config({'kind':'GRASS','scale':.1})))
        surface=[[[-40,-40,0],[40,-40,0],[40,40,0]],[[-40,-40,0],[40,40,0],[-40,40,0]]]
        q=yard(e,c,ids[0],'CREATE',points=[[-22,-8],[-18,-8],[-18,-4],[-22,-4]],surface_triangles=surface);self.assertFalse(q['blocked'],q['report']);e=q['environment']
        self.assertIn('마당',placement_reason(e.data,g,[-20,-6],lambda x,y:0,config({'kind':'GRASS','scale':.1})))
        region=e.data['parcels'][ids[0]]['region_id'];q=facility(e,c,region,'CREATE',kind='BIN',position=[22,20],surface_triangles=surface);self.assertFalse(q['blocked'],q['report']);e=q['environment']
        self.assertIn(q['report']['facility_id'],placement_reason(e.data,g,[22,20],lambda x,y:0,config({'kind':'GRASS','scale':.1})))

    def test_replace_and_edit_cannot_bypass_shared_road_protection(self):
        e,c,g,alias=self.fixture();s={'seed':42,'ground_id':g,**{k:e.data['grounds'][g][k] for k in ('owner_id','frame_id')},'resource_version':4}
        s=freeze(s,{'GRASS':[[0,-8,0,.1,.7,2,'legacy-root-plant']]});s['extensions']['org.buildingcreator.vegetation_edit']['version']='1.1.0';e=e.edited(lambda d:d['vegetation'].__setitem__(g,s));raw=e.dumps();plan=EnvironmentGenerator().generate(e)
        q=stroke(e,c,g,plan,[[0,-8,0]],'REPLACE',{'kind':'ROCK'},lambda x,y:0)
        self.assertFalse(q['report']['replaced']);self.assertEqual(s['frozen_points'],q['environment'].data['vegetation'][g]['frozen_points'])
        with self.assertRaisesRegex(ValueError,'도로'):stroke(e,c,g,plan,[[0,-8,0]],'EDIT',{'kind':'GRASS'},lambda x,y:0,entity_id='legacy-root-plant')
        self.assertEqual(raw,e.dumps())

    def test_water_distance_uses_the_explicit_other_frame_on_shared_ground(self):
        e,c,g,alias=self.fixture();d=e.to_dict();road=next(r for r in d['roads'].values() if r['ground_id']!=alias)
        d['water_edges']['legacy-water']={'ground_id':road['ground_id'],'frame_id':road['frame_id'],'points':[[-2,9,0],[2,9,0]],'width':2}
        options=config({'kind':'GRASS','scale':.1,'water_distance':2})
        self.assertEqual('물가 제외',placement_reason(d,g,[70,9],lambda x,y:0,options))
        self.assertIsNone(placement_reason(d,g,[0,9],lambda x,y:0,options))

    def test_copied_mesh_authored_points_are_not_omitted_from_plan(self):
        e,c,g,alias=self.fixture();q=self.apply(e,c,g,[[0,9,0]],radius=2)
        expected={p[6]:(kind,[*p[:2],*p[3:]]) for kind,p in rows(q['environment'].data['vegetation'][g])};self.assertTrue(expected)
        plan=EnvironmentGenerator().generate(q['environment']);actual={}
        for entry in plan.components:
            if not entry.component['semantic'].startswith('scatter:'+g+':'):continue
            for kind,values in entry.geometry_value('groups').items():
                for row in values:
                    self.assertNotIn(row[6],actual);actual[row[6]]=(kind,[*row[:2],*row[3:]])
        self.assertEqual(expected,actual)
        self.assertEqual(plan,EnvironmentGenerator().generate(type(e).loads(q['environment'].dumps())))
        self.assertEqual('1.1.0',q['environment'].data['vegetation'][g]['extensions']['org.buildingcreator.vegetation_edit']['version'])
        cached=EnvironmentGenerator();first=cached.generate(q['environment']);self.assertEqual(first,cached.generate(q['environment']))
        self.assertGreater(cached.metrics['scatter_reused'],0)

    def test_mesh_frozen_point_hole_and_locked_height_fail_explicitly(self):
        from building_creator.generators.environment import mesh_scatter_tiles
        mesh={'vertices':[[0,0,0],[10,0,0],[0,10,0]],'triangles':[[0,1,2]]}
        settings=freeze({'resource_version':4},{'GRASS':[[9,9,0,.1,0,0,'hole']]})
        with self.assertRaisesRegex(ValueError,'지지면'):list(mesh_scatter_tiles({},settings,mesh))
        settings=freeze({'resource_version':4},{'GRASS':[[1,1,3,.1,0,0,'locked']]})
        settings['extensions']['org.buildingcreator.vegetation_edit']['entities']['locked']={'locked':True}
        with self.assertRaisesRegex(ValueError,'접지'):list(mesh_scatter_tiles({},settings,mesh))

    def test_legacy_hidden_mesh_population_requires_explicit_safe_edit(self):
        e,c,g,alias=self.fixture();settings={'seed':42,'resource_version':4,**{k:e.data['grounds'][g][k] for k in ('owner_id','frame_id')},'ground_id':g}
        settings=freeze(settings,{'GRASS':[[0,-8,0,.1,0,0,'hidden-old-point']]});e=e.edited(lambda d:d['vegetation'].__setitem__(g,settings));raw=e.dumps();plan=EnvironmentGenerator().generate(e)
        self.assertFalse(any(p.component['semantic'].startswith('scatter:'+g+':') for p in plan.components))
        with self.assertRaisesRegex(ValueError,'hidden-old-point'):self.apply(e,c,g,[[0,9,0]],radius=1)
        q=stroke(e,c,g,plan,[[0,-8,0]],'REMOVE',{},lambda x,y:0)
        self.assertEqual(['hidden-old-point'],q['report']['removed']);self.assertEqual('1.1.0',q['environment'].data['vegetation'][g]['extensions']['org.buildingcreator.vegetation_edit']['version']);self.assertEqual(raw,e.dumps())

    def test_authored_mesh_population_survives_grouping_and_existing_ground_link(self):
        from building_creator.core.environment import EnvironmentDocument
        from building_creator.core.city import CityDocument
        from building_creator.application.commands.ground import copy_surface,link_village
        from building_creator.application.commands.village import group_existing
        from building_creator.core.ground_surface import definition
        mesh={'vertices':[[-10,-10,0],[10,-10,0],[10,10,0],[-10,10,0]],'faces':[[0,1,2,3]],'triangles':[[0,1,2],[0,2,3]],'face_materials':[0]}
        e,c,g=copy_surface(EnvironmentDocument(),CityDocument(),mesh,[]);q=self.apply(e,c,g,[[0,0,0]],radius=2);e=q['environment'];expected=len(q['report']['added']);self.assertTrue(expected)
        e,c,v=group_existing(e,c,'Authored mesh plants',pivot=[0,0,0]);e,c,target=copy_surface(e,c,mesh,[]);e,c=link_village(e,c,v,target,definition(e,target))
        plan=EnvironmentGenerator().generate(e);actual=[row for entry in plan.components if entry.component['semantic'].startswith('scatter:'+g+':') for values in entry.geometry_value('groups').values() for row in values]
        self.assertEqual(expected,len(actual));self.assertEqual(plan,EnvironmentGenerator().generate(EnvironmentDocument.loads(e.dumps())))


if __name__=='__main__':unittest.main()
