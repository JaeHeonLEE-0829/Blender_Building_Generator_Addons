"""Portable image transition across the existing shared design/ground transaction."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import tempfile,time
import bpy
from test_ground_modes import GroundModesIntegrationTests,inventory
from building_creator.blender import runtime,thumbnail_jobs
from building_creator.blender.adapters.city import source_scene,load_city
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter
from building_creator.blender.adapters.execution import load_blueprint,load_plan,BlenderExecutionAdapter
from building_creator.blender.persistence import presets
from building_creator.blender.property_groups.settings import synchronize
from building_creator.operators import jobs
from building_creator.operators.presets import save_design
from building_creator.validation.reconciliation import reconcile


class PortableLinkedDesignImages(GroundModesIntegrationTests):
    def test_shared_design_preset_failure_restores_ground_and_success_keeps_sites(self):
        env,city,vid,bps=self.village(buildings=True);bid=next(iter(bps));source=source_scene(bid)
        bp=load_blueprint(bid);synchronize(source.bc_settings,bp);bpy.context.window.scene=source
        obj=next(o for o in source.objects if o.get('bc_semantic')=='BUILDING.MASSING')
        for o in source.objects:o.select_set(False)
        obj.select_set(True);source.view_layers[0].objects.active=obj
        with tempfile.TemporaryDirectory() as root,patch.object(presets,'directory',return_value=Path(root)),patch.object(thumbnail_jobs,'preset'),patch.object(thumbnail_jobs,'design'):
            image_path=Path(root)/'shared.png';image=bpy.data.images.new('Shared original image',width=2,height=2)
            image.pixels=[.1,.2,.3,1.]*4;image.filepath_raw=str(image_path);image.file_format='PNG';image.save();bpy.data.images.remove(image)
            image_bytes=image_path.read_bytes();source_bp=bp.edited(lambda d:d['parameters'].update({'site.width':bp.parameters['site.width']+.25,'material.surface_version':2,'material.wall_texture':'IMAGE','material.texture_color_image':str(image_path)}))
            preset=save_design(source_bp,'Shared portable image',include_textures=True);raw_preset=preset.read_bytes();image_path.rename(image_path.with_suffix('.retained'))
            before=self.state();before_bp=bp.dumps();before_plan=load_plan(bid).hash;ids=inventory()
            site_ids=set(env.data['sites']);placements=city.data['placements']
            def run(change=False):
                self.assertEqual({'RUNNING_MODAL'},bpy.ops.building_creator.generate(preset_file=str(preset),target_building=bid,expected_hash=bp.hash))
                deadline=time.monotonic()+60;changed=False
                while jobs.generation_running():
                    op=next(iter(jobs._active));stage=runtime.monitor.recent()[0]['stage']
                    if change and stage=='PERSIST' and not changed:preset.write_bytes(raw_preset+b' ');changed=True
                    op.modal(bpy.context,SimpleNamespace(type='TIMER',timer=op._timer));time.sleep(.001)
                    if time.monotonic()>deadline:self.fail('Shared image transition timed out')
                return runtime.monitor.recent()[0]['state'],changed
            state,changed=run(True);self.assertTrue(changed);self.assertEqual('ROLLED_BACK',state)
            self.assertEqual(before,self.state());self.assertEqual(before_bp,load_blueprint(bid).dumps());self.assertEqual(before_plan,load_plan(bid).hash);self.assertEqual(ids,inventory())
            preset.write_bytes(raw_preset);state,_=run();self.assertEqual('SUCCESS',state)
            actual=load_blueprint(bid);self.assertEqual(image_bytes,Path(actual.parameters['material.texture_color_image']).read_bytes())
            self.assertEqual(site_ids,set(load_environment(self.scene).data['sites']));self.assertEqual(placements,load_city(self.scene).data['placements'])
            self.assertEqual([],reconcile(load_plan(bid),BlenderExecutionAdapter(source).bindings(bid)))
            self.assertEqual([],reconcile(load_environment_plan(self.scene),EnvironmentAdapter(self.scene).bindings(env.building_id)))
