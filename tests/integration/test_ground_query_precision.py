"""Translation-stable actual ground queries, real holes and legacy evidence."""
from pathlib import Path
import types,zipfile
from array import array
from test_road_curves_native import RoadCurvesNative
from building_creator.blender.ground_sources import value_surface,mesh_snapshot,source_evidence
from building_creator.blender.road_runtime import proposal
from building_creator.blender.adapters.environment import load_environment
from building_creator.core.city import CityDocument
from building_creator.core.values import new_id
from building_creator.core.roads import promote
from building_creator.core.frames import point
from building_creator.application.commands.village import group_existing,transform
from building_creator.generators.environment import hillside


class GroundQueryPrecisionNative(RoadCurvesNative):
    def test_graded_curve_fractional_inputs_and_moved_frames_keep_actual_ground_coverage(self):
        for n,offset in enumerate((0,37.125,6500,25000.375)):
            print('Fractional native curve offset start:',offset,flush=True)
            if n:self.tearDown();self.setUp()
            env=hillside(size=64,road=False);gid=next(iter(env.data['grounds']))
            env=env.edited(lambda d:(d['vegetation'].clear(),d['grounds'][gid].update(slope=[0,0],amplitude=0)))
            env,city,owner=group_existing(env,CityDocument(),'Precision fixture',pivot=[0,0,0])
            rid=new_id('road');region=next(iter(env.data['regions']));fid=env.data['grounds'][gid]['frame_id']
            def road(d):
                d['version']='1.7.0'
                value={'points':[[.375,-20.125,.06],[24.375,-20.125,.06]],'width':4,'sidewalk':1,'blend':3,'ground_id':gid,'owner_id':owner,'frame_id':fid,'extensions':{},'future':{'keep':[1,2]}}
                promote(value,rid,region);d['roads'][rid]=value
            env=env.edited(road);env=transform(env,owner,[offset,offset*.125,1.375],0)
            self.publish({'environment':env,'city':city});s=self.scene.bc_environment
            s.road_action='CURVE';s.road_region_id=region;s.road_selection_id=rid;s.road_segment_id=env.data['roads'][rid]['segment_ids'][0]
            frame=env.data['frames'][fid]
            s.road_handle_start=point(frame,[8.375,-12.125,.12]);s.road_handle_end=point(frame,[16.375,-12.125,.16])
            raw=self.state();p=proposal(self.scene)
            self.assertFalse(p['blocked'],(offset,p['report']['reasons']));self.assertEqual(raw,self.state())
            self.publish(p);self.health();actual=load_environment(self.scene)
            print('Fractional native curve offset verified:',offset,flush=True)
            self.assertEqual(env.data['roads'][rid]['point_ids'],actual.data['roads'][rid]['point_ids'])
            self.assertEqual(env.data['roads'][rid]['future'],actual.data['roads'][rid]['future'])

    def test_tiny_real_holes_and_outside_still_block_at_large_fractional_world_origins(self):
        half=.00025
        local=[[-1,-1,1.375],[1,-1,1.375],[1,1,1.375],[-1,1,1.375],[-half,-half,1.375],[half,-half,1.375],[half,half,1.375],[-half,half,1.375]]
        faces=[]
        for a,b,c,d in ((0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)):faces.extend(((a,b,c),(a,c,d)))
        for offset in (0,6500,25000.375):
            vertices=[[p[0]+offset,p[1]+offset*.125,p[2]] for p in local]
            polygon=[[offset+x,offset*.125+y] for x,y in ((-.2,-.2),(.2,-.2),(.2,.2),(-.2,.2))]
            sample=value_surface(vertices,faces)
            with self.assertRaisesRegex(ValueError,'빈 공간'):sample.covered(polygon)
            filled=value_surface(vertices,faces+[(4,5,6),(4,6,7)])
            filled.covered(polygon);self.assertAlmostEqual(1.375,filled(offset,offset*.125),places=7)
            with self.assertRaises(ValueError):filled.covered([[offset+1.1,offset*.125],[offset+1.2,offset*.125],[offset+1.2,offset*.125+.1]])

    def test_precise_native_query_vertices_preserve_exact_legacy_snapshot_and_source_evidence(self):
        obj=self.source(x=6500);obj.data.vertices[0].co.x+=.00001
        self.scene.view_layers[0].update()
        R=Path(__file__).resolve().parents[2];legacy=types.ModuleType('actual63c4_ground_sources')
        archive=R/'.local/environment-v1/full-goal-20261025/road-curves-63c4-before-query-precision/building_creator-0.8.50.zip'
        with zipfile.ZipFile(archive) as z:exec(compile(z.read('building_creator/blender/ground_sources.py'),'actual63c4','exec'),legacy.__dict__)
        expected,materials=legacy.mesh_snapshot(self.scene,obj);signature=legacy.source_evidence(self.scene,obj)
        query=[];actual,now=mesh_snapshot(self.scene,obj,query_vertices=query)
        self.assertEqual(expected,actual);self.assertEqual(materials,now);self.assertEqual(signature,source_evidence(self.scene,obj))
        self.assertNotEqual(actual['vertices'],query)
        matrix=tuple(map(tuple,obj.matrix_world));co=tuple(obj.data.vertices[0].co)
        self.assertEqual([sum(matrix[i][j]*co[j] for j in range(3))+matrix[i][3] for i in range(3)],query[0])
