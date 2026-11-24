"""Captured local geometry receives its declared adapter exactly once."""
from pathlib import Path
import tempfile,unittest
from types import SimpleNamespace
from unittest.mock import patch
import bpy
from mathutils import Matrix,Quaternion,Vector
from building_creator.blender.adapters.assets import prepare_asset
from building_creator.blender.adapters.asset_sources import _ids
from building_creator.blender.adapters.environment import facts
from building_creator.blender.adapters.thumbnails import render_thumbnail,_settings
from building_creator.blender.adapters import thumbnails
from building_creator.blender import cache_runtime
from building_creator.application.services.disk_cache import ManagedCache
from building_creator.core.values import Transform,digest

class AssetThumbnailTransformNative(unittest.TestCase):
    def test_captured_adapter_once_custom_identity_and_legacy_source_transform(self):
        initial=_ids();before_scene=bpy.context.window.scene
        scene=bpy.data.scenes.new('Private thumbnail transform');bpy.context.window.scene=scene
        try:
            mesh=bpy.data.meshes.new('Copied local geometry');mesh.from_pydata([(0,0,0),(2,0,0),(0,1,0),(0,0,3)],[],[(0,2,1),(0,1,3),(1,2,3),(2,0,3)])
            source=bpy.data.objects.new('User original transformed source',mesh);scene.collection.objects.link(source)
            source.location=(7.125,-3.375,.5);source.rotation_euler.z=.4;source.scale=(2,.5,1.25);source['user_data']={'keep':[2,3]};bpy.context.view_layer.update()
            before=digest(facts(source));inventory=set(_ids())
            asset=prepare_asset(source,'FIXTURE.THUMBNAIL').to_dict()
            def matrix(transform):return Matrix.LocRotScale(Vector(transform['position']),Quaternion(transform['rotation_quaternion']),Vector(transform['scale']))
            for case in ('captured_source_adapter','captured_custom_identity','legacy_OBJECT'):
                with self.subTest(case=case),tempfile.TemporaryDirectory() as directory:
                    import copy
                    document=copy.deepcopy(asset)
                    if case=='captured_custom_identity':document['adapter_transform']=Transform(space='ASSET').to_dict()
                    if case=='legacy_OBJECT':
                        document['source']={'kind':'OBJECT','locator':'fixture'};document['extensions'].pop('org.buildingcreator.geometry')
                    self.assertEqual(1 if case=='legacy_OBJECT' else 2,_settings(document)[0]['renderer_version'])
                    expected=matrix(document['adapter_transform'])
                    if case=='legacy_OBJECT':expected=expected@source.matrix_world
                    observed=[]
                    def capture_render(*args,**kwargs):
                        studio=bpy.data.scenes[kwargs['scene']];subject=next(o for o in studio.objects if o.type=='MESH')
                        observed.append(subject.matrix_world.copy());raise RuntimeError('Intentional matrix observation before render')
                    native=SimpleNamespace(data=bpy.data,context=bpy.context,app=bpy.app,path=bpy.path,ops=SimpleNamespace(render=SimpleNamespace(render=capture_render)))
                    with patch.object(cache_runtime,'derived_store',return_value=ManagedCache(directory,reserve=0)),patch.object(thumbnails,'bpy',native),self.assertRaisesRegex(RuntimeError,'Intentional matrix observation'):
                        render_thumbnail(source,document)
                    self.assertEqual(inventory,set(_ids()),'Temporary native IDs must be removed even on interrupted render')
                    self.assertEqual(before,digest(facts(source)),'Source geometry/transform/material/custom data changed')
                    self.assertEqual(1,len(observed));error=max(abs(observed[0][r][c]-expected[r][c]) for r in range(4) for c in range(4))
                    self.assertLess(error,1e-6,(case,list(map(list,observed[0])),list(map(list,expected))))
        finally:
            bpy.context.window.scene=before_scene;bpy.data.batch_remove([v for ptr,v in _ids().items() if ptr not in initial])
