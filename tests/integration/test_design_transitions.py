"""Real Blender transaction, material, normal, preset and non-destructive checks."""
from pathlib import Path
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src'))
import bpy
import building_creator
from building_creator.blender import runtime
from building_creator.blender.adapters.execution import BlenderExecutionAdapter,load_blueprint,load_plan,object_facts
from building_creator.blender.property_groups.settings import synchronize
from building_creator.blender.persistence import presets
from building_creator.operators import jobs
from building_creator.application.commands.designs import capture_preset,switch_profile
from building_creator.application.services.transaction import BuildingTransaction
from building_creator.profiles.authoring import create_blueprint


class DesignTransitionsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        building_creator.register()

    @classmethod
    def tearDownClass(cls):
        building_creator.unregister()

    def setUp(self):
        self.original=bpy.context.scene
        self.scene=bpy.data.scenes.new('Design transition test')
        bpy.context.window.scene=self.scene
        bp=create_blueprint(parameters={'building.floor_count':1,'facade.bays':2,'vegetation.count':3,
                                       'vegetation.style':'PAINTERLY','vegetation.wind':.06,'roof.design':'MINIMAL'})
        with runtime.MutationGuard():
            self.bp,self.plan,_=runtime.service(self.scene).generate(bp)
        synchronize(self.scene.bc_settings,self.bp)
        root=next(o for o in self.scene.objects if o.get('bc_semantic')=='BUILDING.MASSING')
        self.scene.view_layers[0].objects.active=root
        root.select_set(True)

    def tearDown(self):
        jobs.cancel_all()
        bpy.context.window.scene=self.original
        for obj in list(self.scene.objects):
            bpy.data.objects.remove(obj,do_unlink=True)
        bpy.data.scenes.remove(self.scene)
        for text in list(bpy.data.texts):
            if text.get('bc_building_id')==self.bp.building_id:
                bpy.data.texts.remove(text)

    def drain(self,cancel=False):
        op=next(iter(jobs._active)); start=time.monotonic(); requested=False
        while jobs.generation_running():
            stage=runtime.monitor.recent()[0]['stage']
            if cancel and stage=='APPLY' and not requested:
                runtime.monitor.cancel(); requested=True
            op.modal(bpy.context,SimpleNamespace(type='TIMER',timer=op._timer))
            if time.monotonic()-start>60:
                self.fail('Transition did not complete')
            time.sleep(.001)
        return runtime.monitor.recent()[0]['state']

    def test_card_material_normals_and_live_wind(self):
        plants=[o for o in self.scene.objects if o.get('bc_semantic','').startswith('VEGETATION.')]
        for obj in plants:
            self.assertTrue(obj.data.has_custom_normals)
            self.assertEqual(1,obj.data.get('bc_corner_normals_contract'))
            self.assertTrue(any(m.type=='NODES' and m.node_group.get('bc_contract_id')=='org.buildingcreator.foliage_wind'
                                for m in obj.modifiers))
            card=next(m for m in obj.data.materials if m.get('bc_brush_card_version'))
            self.assertTrue(any(n.type=='BSDF_TRANSPARENT' for n in card.node_tree.nodes))
            original=[list(v.co) for v in obj.data.vertices]
            self.scene.frame_set(12); self.scene.view_layers[0].update()
            evaluated=obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
            mesh=evaluated.to_mesh()
            self.assertTrue(any((a.co-b.co).length>1e-5 for a,b in zip(obj.data.vertices,mesh.vertices)))
            evaluated.to_mesh_clear()
            self.assertEqual(original,[list(v.co) for v in obj.data.vertices])
        self.assertEqual([],runtime.service(self.scene).health(self.bp,self.plan))

    def test_transition_reuses_objects_and_cancellation_restores_exact_state(self):
        before={o['bc_component_id']:o.as_pointer() for o in self.scene.objects if o.get('bc_component_id')}
        signature=BlenderExecutionAdapter(self.scene).snapshot_signature(self.bp.building_id)
        self.assertEqual({'RUNNING_MODAL'},bpy.ops.building_creator.generate(target_profile='HOUSE'))
        self.assertEqual('CANCELLED',self.drain(cancel=True))
        self.assertEqual(signature,BlenderExecutionAdapter(self.scene).snapshot_signature(self.bp.building_id))
        self.assertEqual('APARTMENT',self.scene.bc_settings.profile)
        self.assertEqual({'RUNNING_MODAL'},bpy.ops.building_creator.generate(target_profile='HOUSE'))
        self.assertEqual('SUCCESS',self.drain())
        bp=load_blueprint(self.bp.building_id)
        self.assertEqual('HOUSE',self.scene.bc_settings.profile)
        after={o['bc_component_id']:o.as_pointer() for o in self.scene.objects if o.get('bc_component_id')}
        common=set(before)&set(after)
        self.assertGreater(len(common),10)
        self.assertTrue(all(before[cid]==after[cid] for cid in common))
        door=next(o for o in self.scene.objects if o.get('bc_semantic')=='OPENING.DOOR.MAIN')
        self.assertTrue(any(m.type=='BEVEL' for m in door.modifiers))
        self.assertEqual([],runtime.service(self.scene).health(bp,load_plan(bp.building_id)))

    def test_save_before_transition_captures_pending_values_and_preset_apply(self):
        with tempfile.TemporaryDirectory() as root,patch.object(presets,'directory',return_value=Path(root)):
            self.scene.bc_settings.color=(.1,.25,.3,1)
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.design_transition(
                target_profile='HOUSE',save_before='SAVE',preset_name='Before switching'))
            self.assertEqual('SUCCESS',self.drain())
            files=list(Path(root).glob('*.json'))
            self.assertEqual(1,len(files))
            saved=presets.read(files[0])
            self.assertAlmostEqual(.1,saved['blueprint']['parameters']['material.color'][0])
            self.assertEqual('APARTMENT',saved['blueprint']['parameters']['building.type'])
            self.assertEqual({'RUNNING_MODAL'},bpy.ops.building_creator.generate(preset_file=str(files[0])))
            self.assertEqual('SUCCESS',self.drain())
            self.assertEqual('APARTMENT',self.scene.bc_settings.profile)
            self.assertEqual(self.bp.building_id,load_blueprint(self.bp.building_id).building_id)

    def test_portable_image_preset_apply_and_changed_preset_rollback(self):
        from building_creator.operators.presets import save_design
        from building_creator.blender import thumbnail_jobs
        from building_creator.blender.village_runtime import inventory
        from building_creator.blender.persistence.village_textures import PresetPublication
        with tempfile.TemporaryDirectory() as root,patch.object(presets,'directory',return_value=Path(root)),patch.object(thumbnail_jobs,'preset'):
            image_path=Path(root)/'original.png';image=bpy.data.images.new('Transition source image',width=2,height=2)
            image.pixels=[.2,.3,.4,1.]*4;image.filepath_raw=str(image_path);image.file_format='PNG';image.save();bpy.data.images.remove(image)
            original=image_path.read_bytes();source=self.bp.edited(lambda d:d['parameters'].update({'material.surface_version':2,'material.wall_texture':'IMAGE','material.texture_color_image':str(image_path)}))
            path=save_design(source,'Portable transition',include_textures=True);encoded=path.read_bytes();image_path.rename(image_path.with_suffix('.retained'))
            raw=load_blueprint(self.bp.building_id).dumps();oldplan=load_plan(self.bp.building_id).hash;before=inventory();signature=BlenderExecutionAdapter(self.scene).snapshot_signature(self.bp.building_id)
            self.assertEqual({'RUNNING_MODAL'},bpy.ops.building_creator.generate(preset_file=str(path)))
            op=next(iter(jobs._active));deadline=time.monotonic()+60;changed=False
            while jobs.generation_running():
                stage=runtime.monitor.recent()[0]['stage']
                if stage=='PERSIST' and not changed:path.write_bytes(encoded+b' ');changed=True
                op.modal(bpy.context,SimpleNamespace(type='TIMER',timer=op._timer));time.sleep(.001)
                if time.monotonic()>deadline:self.fail('Portable transition did not complete')
            self.assertTrue(changed);self.assertEqual('ROLLED_BACK',runtime.monitor.recent()[0]['state'])
            self.assertEqual(raw,load_blueprint(self.bp.building_id).dumps());self.assertEqual(oldplan,load_plan(self.bp.building_id).hash)
            self.assertEqual(before,inventory());self.assertEqual(signature,BlenderExecutionAdapter(self.scene).snapshot_signature(self.bp.building_id))
            folder=Path(bpy.utils.user_resource('CONFIG',path=PresetPublication.directory));self.assertFalse(folder.exists() and any(folder.iterdir()))
            path.write_bytes(encoded);self.assertEqual({'RUNNING_MODAL'},bpy.ops.building_creator.generate(preset_file=str(path)))
            self.assertEqual('SUCCESS',self.drain());actual=load_blueprint(self.bp.building_id);copy=Path(actual.parameters['material.texture_color_image'])
            self.assertEqual(original,copy.read_bytes());self.assertEqual(original,image_path.with_suffix('.retained').read_bytes())
            self.assertEqual([],runtime.service(self.scene).health(actual,load_plan(actual.building_id)))

    def test_preset_library_selection_survives_directory_insertion_and_draw_is_cached(self):
        with tempfile.TemporaryDirectory() as root,patch.object(presets,'directory',return_value=Path(root)):
            first=presets.save(capture_preset(self.bp,'First'))
            self.scene.bc_settings.building_preset=first.name
            presets.items(None,None)
            with patch.object(presets,'read',side_effect=AssertionError('Unexpected repeated preset parse')):
                presets.items(None,None)
            second=presets.save(capture_preset(self.bp,'Second'))
            # Force an entry before the original, independent of random UUID order.
            second.rename(Path(root)/'00000000-second.json')
            presets.items(None,None)
            self.assertEqual(first.name,self.scene.bc_settings.building_preset)

    def test_external_mesh_edits_are_blocked_without_overwrite(self):
        door=next(o for o in self.scene.objects if o.get('bc_semantic')=='OPENING.DOOR.MAIN')
        door.data.vertices[0].co.x+=.08
        before=object_facts(door)
        self.assertEqual({'RUNNING_MODAL'},bpy.ops.building_creator.generate(target_profile='HOUSE'))
        self.assertEqual('FAILED',self.drain())
        self.assertEqual(before,object_facts(door))
        self.assertEqual('APARTMENT',load_blueprint(self.bp.building_id).to_dict()['parameters']['building.type'])

    def test_normals_edits_are_detected(self):
        obj=next(o for o in self.scene.objects if o.get('bc_semantic')=='VEGETATION.TREE')
        obj.data.normals_split_custom_set([(0,0,1)]*len(obj.data.loops))
        self.assertTrue(runtime.service(self.scene).health(self.bp,self.plan))

    def test_accepted_mesh_uvs_and_user_modifier_survive_profile_transition(self):
        from building_creator.blender.adapters.editing import resolve_edit
        door=next(o for o in self.scene.objects if o.get('bc_semantic')=='OPENING.DOOR.MAIN')
        door.data.vertices[0].co.x+=.05
        door.data.uv_layers.active.data[0].uv=(.37,.81)
        extra=door.modifiers.new('Artist finish','BEVEL'); extra.width=.002
        with runtime.MutationGuard():
            bp,plan=resolve_edit(self.scene,door,self.bp,self.plan,'ACCEPT',runtime.diagnostics())
        saved=bp.to_dict()['components'][door['bc_component_id']]['extensions']['org.buildingcreator.override']['geometry']
        self.assertAlmostEqual(.37,saved['corner_uvs'][0][0][0])
        before=object_facts(door); identity=door.as_pointer()
        self.assertEqual({'RUNNING_MODAL'},bpy.ops.building_creator.generate(target_profile='HOUSE'))
        self.assertEqual('SUCCESS',self.drain())
        self.assertEqual(identity,door.as_pointer())
        self.assertEqual(before,object_facts(door))

    def test_wind_node_edit_is_detected(self):
        obj=next(o for o in self.scene.objects if o.get('bc_semantic')=='VEGETATION.TREE')
        group=next(m.node_group for m in obj.modifiers if m.type=='NODES' and m.node_group.get('bc_node_inputs_contract'))
        node=next(n for n in group.nodes if n.type=='MATH' and n.operation=='SUBTRACT')
        old=node.inputs[1].default_value
        try:
            node.inputs[1].default_value=.9
            self.assertTrue(runtime.service(self.scene).health(self.bp,self.plan))
        finally:
            node.inputs[1].default_value=old


if __name__=='__main__':
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(DesignTransitionsTests)
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():
        sys.exit(1)
