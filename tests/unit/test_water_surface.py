"""Physical water/soil partition and incremental-plan correctness, without bpy."""
from copy import deepcopy
import math
import unittest

from test_water_network import fixture
from building_creator.core.environment import EnvironmentDocument
from building_creator.core.ground_surface import mesh_height,polygon_area
from building_creator.core.regions import overlap
from building_creator.core.water_surface import layout
from building_creator.generators.environment import EnvironmentGenerator


def supported_fixture():
    d,ids=fixture();ground=next(iter(d['grounds'].values()));ground.update(origin=[0,0,7],slope=[0,0],amplitude=0.)
    d['vegetation'].clear()
    return EnvironmentDocument(d),ids


def soil(plan):
    vertices=[];faces=[]
    for item in plan.components:
        if not item.component['semantic'].startswith('terrain:'):continue
        g=item.payload['geometry'];offset=len(vertices);vertices.extend(g['vertices']);faces.extend([[offset+i for i in f] for f in g['faces']])
    return {'vertices':vertices,'triangles':faces}


class WaterSurfaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.environment,cls.ids=supported_fixture();cls.generator=EnvironmentGenerator();cls.plan=cls.generator.generate(cls.environment)

    def test_finite_hubs_partition_without_overlap_and_exact_water_port_edges(self):
        specs=layout(self.environment.data);boundaries={}
        for key,s in specs.items():
            for other,t in specs.items():
                if key<other:self.assertLess(overlap(s['outline'],t['outline']),1e-7,(key,other))
            for f in s['water_faces']:
                for a,b in zip(f,f[1:]+f[:1]):
                    edge=tuple(sorted(tuple(round(x,9) for x in s['water_vertices'][i]) for i in (a,b)));boundaries[edge]=boundaries.get(edge,0)+1
        # Interior ports at the confluence and the two straight DROP endpoints
        # have paired surface edges at exactly the authored water level.
        for name in ('JOIN','CREST','BOTTOM'):
            pos=self.environment.data['water_nodes'][self.ids[name]]['position']
            nearby=[(a,b,count) for (a,b),count in boundaries.items() if abs(a[2]-pos[2])<1e-9 and abs(b[2]-pos[2])<1e-9 and math.dist(a[:2],b[:2])>1.9]
            self.assertTrue(any(count==2 for _,_,count in nearby),name)

    def test_soil_covers_domain_once_and_follows_real_bed_on_coarse_grid(self):
        terrain=soil(self.plan)
        area=sum(polygon_area([terrain['vertices'][i] for i in f]) for f in terrain['triangles'])
        self.assertAlmostEqual(64**2,area,places=6)
        for name in ('JOIN','CREST','BOTTOM'):
            p=self.environment.data['water_nodes'][self.ids[name]]['position'];self.assertAlmostEqual(p[2]-1.02,mesh_height(terrain,*p[:2]),places=6,msg=name)
        for p in ((30,30),(-30,-30),(0,20)):self.assertEqual(7.,mesh_height(terrain,*p))
        # The 10cm spillway is explicitly resolved inside a2m terrain cell.
        self.assertAlmostEqual(2.98,mesh_height(terrain,8.9,0),places=6)
        self.assertAlmostEqual(-.02,mesh_height(terrain,9.1,0),places=6)

    def test_plan_determinism_identity_and_inputs_are_unchanged(self):
        before=self.environment.dumps();d=self.environment.to_dict()
        for name in ('water_nodes','water_edges'):d[name]=dict(reversed(list(d[name].items())))
        second=EnvironmentGenerator().generate(EnvironmentDocument(d));self.assertEqual(self.plan.hash,second.hash);self.assertEqual(before,self.environment.dumps())
        self.assertEqual({x.component_id for x in self.plan.components},{x.component_id for x in second.components})

    def test_level_edit_only_rebuilds_affected_water_and_soil_and_flow_edit_reuses_all_soil(self):
        generator=EnvironmentGenerator();initial=generator.generate(self.environment)
        d=self.environment.to_dict();d['water_nodes'][self.ids['A']]['position'][2]-=.1;d['revision']+=1
        changed=generator.generate(EnvironmentDocument(d));self.assertGreater(generator.metrics['terrain_reused'],0);self.assertGreater(generator.metrics['water_reused'],0);self.assertEqual(0,generator.metrics['shared_buildings_compiled'])
        before=changed.by_id;remote=[x for x in initial.components if x.component['semantic'].startswith('terrain:') and x.hash==changed.by_id[x.component_id].hash]
        self.assertTrue(remote)
        self.assertTrue(all(x is before[x.component_id] for x in remote))
        eid=next(iter(d['water_edges']));d['water_edges'][eid]['flow_speed']=2.;d['revision']+=1
        flow=generator.generate(EnvironmentDocument(d));self.assertEqual(0,generator.metrics['terrain_generated']);self.assertEqual(16,generator.metrics['terrain_reused'])
        self.assertEqual({x.component_id for x in initial.components},{x.component_id for x in flow.components})

    def test_insufficient_bank_height_existing_vegetation_and_protected_refs_block(self):
        d=self.environment.to_dict();next(iter(d['grounds'].values()))['origin'][2]=0
        with self.assertRaisesRegex(ValueError,'강변 바깥'):EnvironmentGenerator().generate(EnvironmentDocument(d))
        d=self.environment.to_dict();gid=next(iter(d['grounds']));scope=next(iter(d['regions'].values()));d['vegetation'][gid]={'owner_id':scope['owner_id'],'frame_id':scope['frame_id'],'frozen_points':{'TREE':[[0,0,7,1,0]]},'density':0,'seed':42,'exclusions':[]}
        with self.assertRaisesRegex(ValueError,'식생'):EnvironmentDocument(d)
        # A stored access corridor is protected independently of its site pad.
        from building_creator.core.values import new_id
        d=self.environment.to_dict();sid=new_id('site');d['sites'][sid]={**{k:scope[k] for k in ('ground_id','owner_id','frame_id')},'polygon':[[18,14],[22,14],[22,18],[18,18]],'height':7.,'access':[[20,14,7],[20,-4,7]],'blend':3.,'extensions':{}}
        with self.assertRaisesRegex(ValueError,'보호 대상'):EnvironmentDocument(d)

    def test_sharp_turn_overlapping_approach_and_affected_neighbour_locks_block(self):
        from building_creator.application.commands.water_network import edge
        from building_creator.core.city import CityDocument
        d=self.environment.to_dict();a=self.ids['A'];d['water_nodes'][a]['position']=[-1,1,5]
        with self.assertRaisesRegex(ValueError,'너무 짧|접근|범위|겹칩니다'):EnvironmentDocument(d)
        d=self.environment.to_dict();incoming=[eid for eid,e in d['water_edges'].items() if e['target_id']==self.ids['JOIN']];d['water_edges'][incoming[1]]['locked']=True;env=EnvironmentDocument(d)
        proposal=edge(env,CityDocument().edited(lambda x:x.update(version='1.2.0')),'EDIT',edge_id=incoming[0],depth=1.5)
        self.assertTrue(proposal['blocked']);self.assertEqual(env.dumps(),proposal['environment'].dumps());self.assertIn('잠금',str(proposal['report']['reasons']))

    def test_village_reimport_has_independent_water_and_control_point_ids(self):
        from building_creator.application.commands.village import capture,merge
        from building_creator.core.city import CityDocument
        from building_creator.core.values import new_id
        d=self.environment.to_dict();eid=next(iter(d['water_edges']));edge=d['water_edges'][eid];a=d['water_nodes'][edge['source_id']]['position'];b=d['water_nodes'][edge['target_id']]['position'];edge['control_points']=[[(x+y)/2 for x,y in zip(a,b)]];edge['point_ids']=[new_id('wpt')];env=EnvironmentDocument(d)
        city=CityDocument().edited(lambda x:x.update(version='1.2.0'));vid=next(iter(d['villages']));preset=capture(env,city,vid,{})
        first,town,_,va=merge(EnvironmentDocument(),CityDocument(),preset,[100,0,0]);both,town,_,vb=merge(first,town,preset,[200,0,0])
        points=[pid for e in both.data['water_edges'].values() for pid in e['point_ids']];self.assertEqual(2,len(points));self.assertEqual(2,len(set(points)));self.assertNotIn(edge['point_ids'][0],points)
        self.assertEqual(12,len(both.data['water_nodes']));self.assertEqual(10,len(both.data['water_edges']));self.assertEqual(2,len({n['frame_id'] for n in both.data['water_nodes'].values()}))
        self.assertEqual(env.data['water_edges'][eid]['point_ids'],preset['payload']['environment']['water_edges'][eid]['point_ids']);self.assertNotEqual(va,vb)


if __name__=='__main__':unittest.main()
