"""Blender realization and CPU render regression for additional geometry controls."""
from pathlib import Path
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src'))
import bpy
from mathutils import Vector
from building_creator.application.services.building import BuildingService
from building_creator.application.services.diagnostics import Diagnostics
from building_creator.blender.adapters.execution import BlenderExecutionAdapter
from building_creator.blender.adapters.assets import capture_asset,registry
from building_creator.profiles.authoring import create_blueprint
from building_creator.generators.geometry import box


class DetailGeometryBlenderTests(unittest.TestCase):
    def setUp(self):
        self.scene=bpy.data.scenes.new('Detail geometry verification')
        self.adapter=BlenderExecutionAdapter(self.scene)
        self.service=BuildingService(self.adapter,Diagnostics())

    def tearDown(self):
        for obj in list(self.scene.objects):
            bpy.data.objects.remove(obj,do_unlink=True)
        bpy.data.scenes.remove(self.scene)
        for text in list(bpy.data.texts):
            if text.get('bc_building_id') or text.get('bc_role')=='asset':
                bpy.data.texts.remove(text)

    def blueprint(self,**parameters):
        return create_blueprint(parameters={'building.floor_count':2,'facade.bays':2,'vegetation.count':0,
                                            'balcony.enabled':False,**parameters})

    def test_bound_asset_fixture_mesh_scales_without_source_mutation(self):
        bp=self.blueprint(**{'fixture.scale':2})
        fixture=next(c for c in bp.to_dict()['components'].values() if c['component_type']=='FIXTURE')
        geometry=box((.5,.2,.4))
        mesh=bpy.data.meshes.new('Fixture source'); mesh.from_pydata(geometry['vertices'],[],geometry['faces'])
        source=bpy.data.objects.new('User fixture source',mesh); self.scene.collection.objects.link(source)
        original=[list(v.co) for v in mesh.vertices]
        asset=capture_asset(source,fixture['semantic']).to_dict()
        bound=bp.edited(lambda doc:doc['asset_bindings'].update({fixture['component_id']:{
            'asset_id':asset['asset_id'],'asset_version':asset['version'],'content_hash':asset['content_hash'],'binding_mode':'EXACT'}}))
        service=BuildingService(self.adapter,Diagnostics(),assets=registry())
        compiled,plan,_=service.generate(bound)
        obj=next(o for o in self.scene.objects if o.get('bc_component_id')==fixture['component_id'])
        self.assertAlmostEqual(1,max(v.co.x for v in obj.data.vertices)-min(v.co.x for v in obj.data.vertices))
        self.assertEqual(original,[list(v.co) for v in source.data.vertices])
        self.assertEqual([],service.health(compiled,plan))

    def test_detail_volumes_realize_own_levels_and_base(self):
        bp=self.blueprint(**{'massing.mechanical':True,'massing.penthouse':{'floor_count':2,'floor_height_m':2},
                             'massing.wings':[{'id':'east','polygon':[[12,0],[16,0],[16,4],[12,4]],'floor_count':1}]})
        compiled,plan,_=self.service.generate(bp)
        details=[o for o in self.scene.objects if o.get('bc_semantic','').startswith('MASSING.')]
        self.assertEqual(3,len(details))
        penthouse=next(o for o in details if o['bc_semantic']=='MASSING.PENTHOUSE')
        self.assertAlmostEqual(4.18,max(v.co.z for v in penthouse.data.vertices)-min(v.co.z for v in penthouse.data.vertices),places=5)
        self.assertAlmostEqual(7.6,penthouse.location.z,places=5)
        self.assertEqual([],self.service.health(compiled,plan))

    def test_vent_and_louver_realize_blades_without_glass(self):
        bp=self.blueprint(**{'facade.cells':{'front.2.1':'VENT','front.2.2':'LOUVER'}})
        compiled,plan,_=self.service.generate(bp)
        openings=[o for o in self.scene.objects if o.get('bc_semantic') in ('OPENING.VENT','OPENING.LOUVER')]
        self.assertEqual(2,len(openings))
        for obj in openings:
            payload=plan.by_id[obj['bc_component_id']].payload['geometry']
            self.assertIn('metal',payload['materials']); self.assertNotIn('glass',payload['materials'])
            self.assertGreater(len(obj.data.polygons),24)
        self.assertEqual([],self.service.health(compiled,plan))

    def test_canopy_supports_and_cpu_render(self):
        compiled,plan,_=self.service.generate(self.blueprint(**{'entrance.canopy':True}))
        canopy=next(o for o in self.scene.objects if o.get('bc_semantic')=='EXTERIOR.CANOPY')
        self.assertLess(min(v.co.z for v in canopy.data.vertices),-2)
        camera_data=bpy.data.cameras.new('Verification camera')
        camera=bpy.data.objects.new('Verification camera',camera_data); self.scene.collection.objects.link(camera)
        camera.location=(23,-27,18); camera.rotation_euler=(Vector((0,0,3))-camera.location).to_track_quat('-Z','Y').to_euler()
        self.scene.camera=camera
        light_data=bpy.data.lights.new('Verification area','AREA'); light_data.energy=2500; light_data.shape='DISK'; light_data.size=12
        light=bpy.data.objects.new('Verification area',light_data); self.scene.collection.objects.link(light)
        light.location=(3,-10,20); light.rotation_euler=(Vector((0,0,3))-light.location).to_track_quat('-Z','Y').to_euler()
        self.scene.render.engine='CYCLES'; self.scene.cycles.device='CPU'; self.scene.cycles.samples=2
        self.scene.render.resolution_x=128; self.scene.render.resolution_y=128; self.scene.render.resolution_percentage=100
        self.scene.render.image_settings.file_format='PNG'
        with tempfile.TemporaryDirectory(prefix='bc-detail-render-') as directory:
            target=Path(directory)/'canopy.png'; self.scene.render.filepath=str(target)
            bpy.ops.render.render(write_still=True,scene=self.scene.name)
            self.assertGreater(target.stat().st_size,1000)
            image=bpy.data.images.load(str(target))
            try:
                pixels=list(image.pixels)
                luminance=[sum(pixels[i:i+3]) for i in range(0,len(pixels),4)]
                self.assertGreater(max(luminance)-min(luminance),.2)
            finally:
                bpy.data.images.remove(image)
        self.assertEqual([],self.service.health(compiled,plan))


if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(DetailGeometryBlenderTests))
    if not result.wasSuccessful():
        raise SystemExit(1)
