"""Exercise registered assignment, site source capture and finish reporting."""
from pathlib import Path
import json
import sys
import unittest

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src'))
import bpy
import building_creator
from building_creator.blender import runtime
from building_creator.blender.adapters.assets import capture_asset
from building_creator.blender.adapters.execution import load_blueprint,load_plan,object_facts
from building_creator.blender.adapters.site import capture_site_boundary
from building_creator.blender.property_groups.settings import synchronize,registered_asset_items
from building_creator.core.values import digest
from building_creator.profiles.authoring import create_blueprint


class AssetSiteFinishTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        building_creator.register()

    @classmethod
    def tearDownClass(cls):
        building_creator.unregister()

    def setUp(self):
        self.original=bpy.context.window.scene
        self.scene=bpy.data.scenes.new('Asset Site Finish Test')
        bpy.context.window.scene=self.scene
        source=create_blueprint(parameters={'vegetation.count':0,'building.floor_count':1,'facade.bays':1,'balcony.enabled':False})
        with runtime.MutationGuard():
            self.blueprint,self.plan,_=runtime.service(self.scene).generate(source)
        synchronize(self.scene.bc_settings,self.blueprint)

    def tearDown(self):
        bid=self.blueprint.building_id
        bpy.context.window.scene=self.original
        for obj in list(self.scene.objects):
            data=obj.data
            bpy.data.objects.remove(obj,do_unlink=True)
            if data and data.users==0:
                if isinstance(data,bpy.types.Mesh):
                    bpy.data.meshes.remove(data)
                elif isinstance(data,bpy.types.Curve):
                    bpy.data.curves.remove(data)
        bpy.data.scenes.remove(self.scene)
        for text in list(bpy.data.texts):
            if text.get('bc_building_id')==bid or text.get('bc_role')=='asset' or text.get('bc_inspector_kind'):
                bpy.data.texts.remove(text)

    def activate(self,obj):
        for other in self.scene.objects:
            other.select_set(False)
        obj.select_set(True)
        self.scene.view_layers[0].objects.active=obj
        bpy.context.view_layer.update()

    def boundary_mesh(self,vertices=None,faces=None):
        mesh=bpy.data.meshes.new('Independent boundary')
        mesh.from_pydata(vertices or [(-3,-2,0),(3,-2,0),(3,2,0),(-3,2,0)],[],faces or [(0,1,2),(0,2,3)])
        mesh.update()
        obj=bpy.data.objects.new('Independent boundary',mesh)
        self.scene.collection.objects.link(obj)
        self.activate(obj)
        return obj

    def test_assign_registered_asset_exact_and_finish_metrics(self):
        target=next(obj for obj in self.scene.objects if obj.get('bc_semantic')=='FIXTURE.AC')
        bpy.ops.mesh.primitive_cube_add(size=.75)
        source=bpy.context.object
        source_state=digest(object_facts(source))
        asset=capture_asset(source,'FIXTURE.AC').to_dict()
        self.activate(target)
        entries=registered_asset_items(self.scene.bc_settings,bpy.context)
        choice=asset['asset_id']+'@'+asset['version']
        self.assertIn(choice,[entry[0] for entry in entries])
        self.scene.bc_settings.asset_choice=choice
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.action(action='ASSIGN_ASSET'))
        saved=load_blueprint(self.blueprint.building_id)
        binding=saved.to_dict()['asset_bindings'][target['bc_component_id']]
        self.assertEqual('EXACT',binding['binding_mode'])
        self.assertEqual(asset['content_hash'],binding['content_hash'])
        self.assertEqual(8,len(target.data.vertices))
        self.assertEqual(source_state,digest(object_facts(source)))
        self.assertEqual([],runtime.service(self.scene).health(saved,load_plan(saved.building_id)))
        before=saved.hash
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.inspect(kind='PERFORMANCE'))
        report=json.loads(next(t for t in bpy.data.texts if t.get('bc_inspector_kind')=='PERFORMANCE').as_string())
        self.assertGreater(report['validation_metrics']['vertices'],0)
        self.assertTrue(report['guidance'])
        self.assertEqual(before,load_blueprint(saved.building_id).hash)

    def test_pointer_asset_registration_and_exact_target_assignment(self):
        target=next(obj for obj in self.scene.objects if obj.get('bc_semantic')=='FIXTURE.AC')
        bpy.ops.mesh.primitive_cube_add(size=.5)
        source=bpy.context.object
        self.scene.bc_settings.asset_source=source
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.register_asset('EXEC_DEFAULT',semantic='FIXTURE.AC'))
        entries=registered_asset_items(self.scene.bc_settings,bpy.context)
        choices=[entry[0] for entry in entries if entry[0]!='NONE']
        self.assertTrue(choices)
        self.scene.bc_settings.asset_choice=choices[-1]
        self.scene.bc_settings.asset_target=target
        self.activate(source)
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.action(action='ASSIGN_ASSET'))
        saved=load_blueprint(self.blueprint.building_id)
        self.assertEqual('EXACT',saved.to_dict()['asset_bindings'][target['bc_component_id']]['binding_mode'])

    def test_reset_button_uses_profile_default(self):
        self.scene.bc_settings.floors=17
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.action(action='RESET_PROPERTY',target_property='floors'))
        self.assertEqual(5,self.scene.bc_settings.floors)

    def test_selected_mesh_boundary_commits_without_source_edits(self):
        source=self.boundary_mesh()
        self.scene.bc_settings.site_source=source
        source.location.z=2
        bpy.context.view_layer.update()
        before=digest(object_facts(source))
        captured=capture_site_boundary(source)
        self.assertEqual(4,len(captured['polygon']))
        managed=next(obj for obj in self.scene.objects if obj.get('bc_building_id'))
        self.activate(managed)
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.action(action='CAPTURE_SITE'))
        saved=load_blueprint(self.blueprint.building_id)
        self.assertEqual(captured['polygon'],saved.to_dict()['parameters']['site.polygon'])
        self.assertEqual(2,saved.to_dict()['extensions']['org.buildingcreator.site_source']['source_elevation'])
        self.assertEqual(before,digest(object_facts(source)))
        self.assertEqual([],runtime.service(self.scene).health(saved,load_plan(saved.building_id)))

    def test_closed_poly_and_bezier_curves_capture(self):
        for kind in ('POLY','BEZIER'):
            with self.subTest(kind=kind):
                curve=bpy.data.curves.new('Boundary curve','CURVE'); curve.dimensions='3D'; curve.resolution_u=2
                spline=curve.splines.new(kind); spline.use_cyclic_u=True
                points=[(-3,-2,0),(3,-2,0),(3,2,0),(-3,2,0)]
                if kind=='POLY':
                    spline.points.add(3)
                    for target,point in zip(spline.points,points):
                        target.co=(*point,1)
                else:
                    spline.bezier_points.add(3)
                    for target,point in zip(spline.bezier_points,points):
                        target.co=point; target.handle_left_type='VECTOR'; target.handle_right_type='VECTOR'
                obj=bpy.data.objects.new('Boundary curve',curve); self.scene.collection.objects.link(obj)
                self.activate(obj)
                result=capture_site_boundary(obj)
                self.assertEqual(6,result['width']); self.assertEqual(4,result['depth'])
                spline.use_cyclic_u=False
                with self.assertRaisesRegex(ValueError,'closed'):
                    capture_site_boundary(obj)

    def test_invalid_nonplanar_and_self_intersecting_boundaries_reject(self):
        source=self.boundary_mesh(vertices=[(-3,-2,0),(3,-2,0),(3,2,1),(-3,2,0)])
        with self.assertRaisesRegex(ValueError,'planar'):
            capture_site_boundary(source)
        mesh=bpy.data.meshes.new('Crossed boundary')
        mesh.from_pydata([(-2,-2,0),(2,2,0),(-2,2,0),(2,-2,0)],[(0,1),(1,2),(2,3),(3,0)],[])
        obj=bpy.data.objects.new('Crossed boundary',mesh); self.scene.collection.objects.link(obj); self.activate(obj)
        with self.assertRaisesRegex(ValueError,'intersecting'):
            capture_site_boundary(obj)


if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(AssetSiteFinishTests))
    if not result.wasSuccessful():
        raise SystemExit(1)
