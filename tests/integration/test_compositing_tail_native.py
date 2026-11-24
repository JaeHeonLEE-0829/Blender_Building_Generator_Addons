"""Real foreign Render Layers capture/publication; provider callbacks separate."""
from pathlib import Path
from array import array
import hashlib,json,os,time,unittest
import bpy
from building_creator.blender.compositor_capture import Capture,read_completed
from building_creator.blender.compositor_resource import tree_facts
from building_creator.blender.adapters.scene_look import SceneLookAdapter,DOCUMENT
from building_creator.blender.look_runtime import PreviewAdapter
from building_creator.blender.village_runtime import inventory
from building_creator.core.compositing import defaults
from building_creator.core.scene_look import SceneLookDocument
from building_creator.core.values import new_id,stable_id,canonical_json,digest
from building_creator.core.contracts.generation import PlanDiffService
from building_creator.application.services.transaction import BuildingTransaction
from building_creator.application.services.diagnostics import Diagnostics
from building_creator.validation.reconciliation import reconcile


def transaction(adapter,doc,previous=None):
    before=previous.plan() if previous else None;diagnostics=Diagnostics()
    return BuildingTransaction(adapter,diagnostics).execute(doc,before,doc.plan(),PlanDiffService().diff(before,doc.plan()),diagnostics.operation())


def fixture():
    def scene(name,color):
        s=bpy.data.scenes.new(name);s.render.engine='BLENDER_EEVEE';s.render.resolution_x=s.render.resolution_y=16;s.render.resolution_percentage=100;s.render.use_compositing=False
        world=bpy.data.worlds.new(name+' World');world.use_nodes=True;world.node_tree.nodes.get('Background').inputs['Color'].default_value=(*color,1.);s.world=world
        cam=bpy.data.objects.new(name+' camera',bpy.data.cameras.new(name+' camera'));s.collection.objects.link(cam);cam.location=(0,0,6);cam.data.type='ORTHO';cam.data.ortho_scale=4;s.camera=cam
        return s
    main=scene('Explicit main capture',(.1,.2,.3));aux=scene('Explicit auxiliary source',(.7,.15,.05));bpy.context.window.scene=main
    vfx=bpy.data.collections.new('Explicit empty VFX');main.collection.children.link(vfx)
    tree=bpy.data.node_groups.new('Original user tail with auxiliary','CompositorNodeTree');tree.interface.new_socket(name='Image',in_out='OUTPUT',socket_type='NodeSocketColor')
    a=tree.nodes.new('CompositorNodeRLayers');a.scene=main;a.layer=main.view_layers[0].name
    b=tree.nodes.new('CompositorNodeRLayers');b.scene=aux;b.layer=aux.view_layers[0].name
    add=tree.nodes.new('ShaderNodeVectorMath');add.operation='ADD';tree.links.new(a.outputs['Image'],add.inputs[0]);tree.links.new(b.outputs['Image'],add.inputs[1]);out=tree.nodes.new('NodeGroupOutput');tree.links.new(add.outputs['Vector'],out.inputs['Image']);tree['user_future']={'preserved':[1,2],'enabled':False}
    main.compositing_node_group=tree;main.use_nodes=True;main.render.use_compositing=True
    return main,aux,vfx


def render(scene,path):
    settings=scene.render.image_settings;settings.media_type='IMAGE';settings.file_format='OPEN_EXR';settings.color_mode='RGBA';settings.color_depth='32';settings.exr_codec='ZIP';scene.render.filepath=str(path);bpy.ops.render.render(write_still=True,scene=scene.name)
    image=bpy.data.images.load(str(path),check_existing=False);pixels=array('f',[0])*len(image.pixels);image.pixels.foreach_get(pixels);bpy.data.images.remove(image);return pixels


class CompositingTailNative(unittest.TestCase):
    def test_actual_capture_neutral_binding_rollback_cancel_save_and_source_guards(self):
        output=Path(os.environ['BC_COMPOSITOR_EVIDENCE']);scene,aux,vfx=fixture();reference=render(scene,output/'reference.exr');original=scene.compositing_node_group;original_facts=tree_facts(original,identity=True)
        capture=Capture(scene,vfx,scene.view_layers[0],directory=output);deadline=time.monotonic()+180
        while capture.poll() is None:
            if time.monotonic()>deadline:capture.cancel();self.fail('Capture timeout')
            time.sleep(.05)
        refs,receipt=capture.result();self.assertEqual(1,receipt['auxiliary_scene_renders']);self.assertEqual('1.2.0',receipt['capture_version']);self.assertEqual(1,len(capture.tail_inputs))
        unchanged=aux.camera.data.ortho_scale;aux.camera.data.ortho_scale+=.125
        with self.assertRaisesRegex(ValueError,'원본 장면'):capture.unchanged()
        aux.camera.data.ortho_scale=unchanged;capture.unchanged()
        with self.assertRaisesRegex(ValueError,'생략하지'):read_completed(capture.root,expected_sha256=hashlib.sha256((capture.root/'capture-result.json').read_bytes()).hexdigest())
        source_set=new_id('cset');tails=[{**item,'source_id':stable_id('csrc',source_set,canonical_json(item['node_path']))} for item in capture.tail_inputs]
        settings=defaults();settings.update(enabled=True,inputs=refs,tail_inputs=tails,capture={'version':1,'mode':'FIXED_FRAME','source_set_id':source_set,'engine':receipt['engine'],'frame':receipt['frame'],'subframe':receipt['subframe'],'layer':receipt['layer']});doc=SceneLookDocument().composite(settings,lighting_active=False)
        class FailPersist(SceneLookAdapter):
            def persist(self,doc,plan):super().persist(doc,plan);raise RuntimeError('Injected after raw document publication')
        def adapter(cls=SceneLookAdapter):
            value=cls(scene);value.compositor.selected_source=vfx;value.compositor.selected_tail_sources={tails[0]['source_id']:aux};return value
        before=inventory();raw=scene.get(DOCUMENT)
        with self.assertRaisesRegex(Exception,'Injected'):transaction(adapter(FailPersist),doc)
        self.assertEqual(raw,scene.get(DOCUMENT));self.assertEqual(before,inventory());self.assertEqual(original,scene.compositing_node_group);self.assertEqual(original_facts,tree_facts(original,identity=True))
        committed=adapter();transaction(committed,doc);self.assertFalse(reconcile(doc.plan(),SceneLookAdapter(scene).bindings(doc.building_id)));root=scene.compositing_node_group
        self.assertEqual(aux,root['bc_compositor_tail_sources'][tails[0]['source_id']]);self.assertEqual(original_facts,tree_facts(original,identity=True))
        actual=render(scene,output/'neutral.exr');self.assertEqual(reference,actual);self.assertFalse(reconcile(doc.plan(),SceneLookAdapter(scene).bindings(doc.building_id)))
        # Real changed preview, then exact restoration through the existing adapter.
        edited=doc.composite({'background':{'color':{'ev':1.}}},lighting_active=False);preview=adapter(PreviewAdapter);before=inventory();raw=scene.get(DOCUMENT);signature=preview.snapshot_signature(doc.building_id);transaction(preview,edited,doc);preview.restore(preview.saved,None)
        self.assertEqual(raw,scene.get(DOCUMENT));self.assertEqual(signature,preview.snapshot_signature(doc.building_id));self.assertEqual(before,inventory())
        path=output/'AuxiliaryInputs.blend';bpy.ops.wm.save_as_mainfile(filepath=str(path));self.assertFalse(reconcile(doc.plan(),SceneLookAdapter(scene).bindings(doc.building_id)))
        (output/'assertions.json').write_text(json.dumps({'source_api_prepared':True,'native_UI_not_claimed':True,'capture_directory':str(capture.root),'raw_document':doc.dumps(),'plan_hash':doc.plan().hash,'source_id':tails[0]['source_id'],'scene':scene.name,'auxiliary':aux.name,'saved_file':str(path),'neutral_pixel_values_exact':True,'publication_failure_exact_raw_plan_resources':True,'changed_preview_cancel_exact':True,'aux_camera_edit_detected':True,'original_tail_exact':True,'capture_receipt':receipt},ensure_ascii=False,indent=2),encoding='utf8');capture.cancel()
