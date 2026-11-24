"""Real material controls, shared urban assets, preset staging and engine export."""
from pathlib import Path
import json
import sys
import tempfile
from types import SimpleNamespace
import unittest

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src'))
import bpy
import building_creator
from building_creator.blender import runtime
from building_creator.blender.adapters.execution import BlenderExecutionAdapter,load_blueprint,load_plan
from building_creator.blender.adapters.export import export_building
from building_creator.blender.property_groups.settings import synchronize,parameter_values
from building_creator.profiles.authoring import create_blueprint


class UrbanDesignIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        building_creator.register()

    @classmethod
    def tearDownClass(cls):
        building_creator.unregister()

    def setUp(self):
        self.original=bpy.context.window.scene
        self.scene=bpy.data.scenes.new('Urban design regression')
        bpy.context.window.scene=self.scene
        with runtime.MutationGuard():
            self.bp,self.plan,_=runtime.service(self.scene).generate(create_blueprint(parameters={
                'building.floor_count':2,'facade.bays':2,'vegetation.count':10,'vegetation.quality':'LOW'}))
        synchronize(self.scene.bc_settings,self.bp)

    def tearDown(self):
        bpy.context.window.scene=self.original
        for obj in list(self.scene.objects):
            bpy.data.objects.remove(obj,do_unlink=True)
        bpy.data.scenes.remove(self.scene)
        for text in list(bpy.data.texts):
            if text.get('bc_building_id')==self.bp.building_id:
                bpy.data.texts.remove(text)

    def test_urban_meshes_share_variants_and_survive_engine_export(self):
        plants=[obj for obj in self.scene.objects if obj.get('bc_semantic','').startswith('VEGETATION.')]
        self.assertEqual(10,len(plants))
        by_family={}
        for obj in plants:
            family=json.loads(obj['bc_payload'])['geometry']['evidence']['source_mesh_family']
            by_family.setdefault(family,set()).add(obj.data.as_pointer())
            self.assertEqual('OBJECT',obj.data['bc_identity_scope'])
            self.assertGreater(len(obj.data.vertices),24)
            if obj.get('bc_semantic')!='VEGETATION.GRASS':
                self.assertTrue(any(p.use_smooth for p in obj.data.polygons))
        self.assertTrue(all(len(meshes)==1 for meshes in by_family.values()))
        self.assertLess(len(by_family),len(plants))
        before=self.bp.hash
        with tempfile.TemporaryDirectory() as folder:
            result=export_building(self.scene,self.bp.building_id,Path(folder)/'urban.glb','GLB',runtime.diagnostics())
            self.assertEqual(len(self.plan.components),result['exported_objects'])
            self.assertGreater(result['size_bytes'],1000)
        self.assertEqual(before,load_blueprint(self.bp.building_id).hash)
        self.assertEqual([],runtime.service(self.scene).health(self.bp,self.plan))

    def test_preset_stages_settings_and_apply_changes_real_roof(self):
        before=load_blueprint(self.bp.building_id).hash
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.design_preset(preset='ROOF_SERVICE'))
        self.assertEqual(before,load_blueprint(self.bp.building_id).hash)
        settings=self.scene.bc_settings
        self.assertTrue(settings.roof_screens)
        edited=self.bp.edited(lambda d:d['parameters'].update(parameter_values(settings,d['parameters'])))
        with runtime.MutationGuard():
            bp,plan,_=runtime.service(self.scene).generate(edited,self.plan)
        hvac=[c.payload for c in plan.components if c.payload['component']['parameters'].get('roof_detail_kind')=='HVAC']
        self.assertEqual(6,len(hvac))
        self.assertTrue(all(c['component']['parameters']['screen'] for c in hvac))
        self.assertEqual([],runtime.service(self.scene).health(bp,plan))
        settings.roof_equipment=0
        bpy.ops.building_creator.design_load()
        self.assertEqual(6,settings.roof_equipment)

    def test_foliage_appearance_and_layout_shortcuts_are_independent(self):
        settings=self.scene.bc_settings
        for key,value in {'vegetation':5,'vegetation_scale':1.3,'vegetation_palette':'AUTUMN',
                          'vegetation_spacing':4.8,'vegetation_tree_width':.75,
                          'vegetation_density':1.4,'vegetation_seed':37}.items():
            setattr(settings,key,value)
        before=parameter_values(settings)
        saved=load_blueprint(self.bp.building_id).hash
        bpy.ops.building_creator.design_preset(preset='FOLIAGE_PAINTERLY')
        self.assertEqual({**before,'vegetation.style':'PAINTERLY'},parameter_values(settings))
        bpy.ops.building_creator.design_preset(preset='GARDEN')
        expected={**before,'vegetation.style':'PAINTERLY','vegetation.layout':'SCATTER'}
        self.assertEqual(expected,parameter_values(settings))
        bpy.ops.building_creator.design_preset(preset='STREET')
        expected['vegetation.layout']='STREET'
        self.assertEqual(expected,parameter_values(settings))
        self.assertEqual(saved,load_blueprint(self.bp.building_id).hash,'Shortcuts only stage changes')
        with runtime.MutationGuard():
            bp,plan,_=runtime.service(self.scene).generate(self.bp.edited(lambda d:d['parameters'].update(
                parameter_values(settings,d['parameters']))),self.plan)
        plants=[c.payload for c in plan.components if c.payload['component']['component_type']=='VEGETATION']
        self.assertTrue(plants)
        self.assertTrue(all(p['geometry']['evidence']['painterly_foliage_version']==2 for p in plants))
        self.assertTrue(all('leaf_card' in p['geometry']['materials'] for p in plants))
        self.assertFalse(runtime.service(self.scene).health(bp,plan))

    def test_role_colors_and_wall_finish_change_only_the_requested_surface(self):
        adapter=BlenderExecutionAdapter(self.scene)
        appearance={'material.color':[.7,.5,.3,1],'material.glass_color':[.1,.3,.4,1],
                    'material.wall_roughness':.8,'material.glass_roughness':.08,
                    'material.wall_texture':'BRICK','material.texture_scale':9.,'material.texture_strength':.4}
        wall=adapter.material('wall',appearance)
        glass=adapter.material('glass',appearance)
        wall_shader=next(n for n in wall.node_tree.nodes if n.type=='BSDF_PRINCIPLED')
        glass_shader=next(n for n in glass.node_tree.nodes if n.type=='BSDF_PRINCIPLED')
        self.assertAlmostEqual(.8,wall_shader.inputs['Roughness'].default_value)
        self.assertAlmostEqual(.08,glass_shader.inputs['Roughness'].default_value)
        self.assertTrue(any(n.type=='TEX_BRICK' for n in wall.node_tree.nodes))
        self.assertFalse(any(n.type=='TEX_BRICK' for n in glass.node_tree.nodes))
        self.assertAlmostEqual(.3,glass_shader.inputs['Base Color'].default_value[1])
        settings=self.scene.bc_settings
        self.assertEqual(self.bp.to_dict()['parameters'],{
            **self.bp.to_dict()['parameters'],**parameter_values(settings,self.bp.to_dict()['parameters'])})
        for field in ('window_width','roof_equipment','vegetation_scale','wall_roughness'):
            self.assertTrue(settings.bl_rna.properties[field].description)

    def test_all_subject_pages_draw_and_unchanged_settings_keep_the_blueprint(self):
        from building_creator.ui.panels.building import BC_PT_building
        from building_creator.ui.controls import GROUPS
        class Layout:
            def __init__(self): self.fields=[]
            def box(self): return self
            def row(self,**kwargs): return self
            def column(self,**kwargs): return self
            def prop(self,owner,field,**kwargs):
                getattr(owner,field)
                self.fields.append(field)
            def template_icon_view(self,owner,field,**kwargs):
                self.prop(owner,field,**kwargs)
            def label(self,**kwargs): pass
            def operator(self,*args,**kwargs): return SimpleNamespace()
            def progress(self,**kwargs): pass
        before=load_blueprint(self.bp.building_id).hash
        for language in ('KO','EN'):
            self.scene.bc_settings.language=language
            for tab,groups in GROUPS.items():
                self.scene.bc_settings.design_tab=tab
                if tab=='LANDSCAPE':
                    solid=Layout()
                    BC_PT_building.draw(SimpleNamespace(layout=solid),bpy.context)
                    self.assertNotIn('vegetation_density',solid.fields)
                    self.assertNotIn('vegetation_wind',solid.fields)
                    self.scene.bc_settings.vegetation_style='PAINTERLY'
                if tab=='SURFACE':
                    ordinary=Layout()
                    BC_PT_building.draw(SimpleNamespace(layout=ordinary),bpy.context)
                    self.assertNotIn('texture_color_image',ordinary.fields)
                    self.scene.bc_settings.wall_texture='TRIM'
                    self.scene.bc_settings.material_style='NPR'
                layout=Layout()
                BC_PT_building.draw(SimpleNamespace(layout=layout),bpy.context)
                self.assertTrue({field for _,_,fields in groups for field in fields}<=set(layout.fields))
                synchronize(self.scene.bc_settings,self.bp)
        self.assertEqual(before,load_blueprint(self.bp.building_id).hash)

    def test_leaf_shading_edit_is_detected_and_explicit_accept_preserves_it(self):
        from building_creator.blender.adapters.editing import resolve_edit
        obj=next(o for o in self.scene.objects if o.get('bc_semantic')=='VEGETATION.TREE')
        obj.data=obj.data.copy()
        face=next(p for p in obj.data.polygons if p.use_smooth)
        face_index=face.index
        face.use_smooth=False
        self.assertTrue(runtime.service(self.scene).health(self.bp,self.plan))
        with runtime.MutationGuard():
            bp,plan=resolve_edit(self.scene,obj,self.bp,self.plan,'ACCEPT',runtime.diagnostics())
        self.assertFalse(plan.by_id[obj['bc_component_id']].payload['geometry']['smooth_faces'][face_index])
        self.assertEqual([],runtime.service(self.scene).health(bp,plan))


if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(UrbanDesignIntegrationTests))
    if not result.wasSuccessful():
        raise SystemExit(1)
