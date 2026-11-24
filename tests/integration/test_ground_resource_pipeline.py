"""Actual existing ground transaction with versioned copied shader inputs."""
from copy import deepcopy
import bpy
from unittest.mock import patch
from threading import Event
from test_ground_modes import GroundModesIntegrationTests,drain
from building_creator.blender.ground_runtime import copy_proposal,accept_proposal
from building_creator.blender.ground_sources import source_evidence
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter,facts
from building_creator.blender.adapters.city import load_city
from building_creator.blender.village_runtime import inventory,commit_steps
from building_creator.blender import runtime
from building_creator.application.commands import ground_resources
from building_creator.core.values import digest
from building_creator.generators.environment import EnvironmentGenerator
from building_creator.core.environment import EnvironmentDocument
from building_creator.blender.observation import material_signature

def plan_value(plan):return (plan.input_hash,[(c.component_id,c.payload_json) for c in plan.components])

class GroundResourcePipeline(GroundModesIntegrationTests):
    def proposal(self):
        obj=self.source();mesh=obj.data
        other=mesh.uv_layers.new(name='Render source UV');other.active_render=True;mesh.uv_layers.active=mesh.uv_layers['Original UV']
        for i,value in enumerate(other.data):value.uv=(i%7/6,i%11/10)
        mesh.polygons[0].use_smooth=True;mesh.normals_split_custom_set([(0,0,1)]*len(mesh.loops))
        original=mesh.materials[0];image=next(n.image for n in original.node_tree.nodes if n.type=='GROUP' for n in n.node_tree.nodes if n.type=='TEX_IMAGE')
        image['vendor']={'future':[1,2]};image.display_aspect=(.8,1.2)
        mesh.materials.append(original);mesh.materials.append(original.copy())
        self.scene.view_layers[0].update();before=source_evidence(self.scene,obj,include_resources=True)
        return obj,before,copy_proposal(self.scene,obj,(200,0,0),include_resources=True)
    def test_owned_ground_resources_realize_independent_local_materials_and_rich_mesh(self):
        original,before,p=self.proposal();g=p['environment'].data['grounds'][p['ground_id']];self.assertEqual('1.21.0',p['environment'].data['version'])
        refs=g['material_refs'];self.assertEqual(refs[0],refs[1]);self.assertNotEqual(refs[0],refs[2]);self.assertEqual(1,len(g['extensions'][ground_resources.KEY]['records']))
        self.publish(p);copied=next(o for o in self.scene.objects if o.get('bc_ground_copy'))
        self.assertEqual(before,source_evidence(self.scene,original,include_resources=True));self.assertIs(copied.data.materials[0],copied.data.materials[1]);self.assertIsNot(copied.data.materials[0],copied.data.materials[2])
        self.assertEqual('Render source UV',next(u.name for u in copied.data.uv_layers if u.active_render));self.assertEqual('Original UV',copied.data.uv_layers.active.name);self.assertTrue(copied.data.has_custom_normals)
        generated=EnvironmentGenerator().generate(load_environment(self.scene));self.assertEqual(plan_value(load_environment_plan(self.scene)),plan_value(generated))
        payload=next(c.payload['geometry'] for c in generated.components if c.geometry_value('ground_id')==p['ground_id'])
        self.assertEqual(g['extensions'][ground_resources.KEY]['bindings'],payload['ground_material_resources']);self.assertNotIn('records',payload)
        # A different native scene realizes from authority alone, with no old
        # material-source registry or source image/object access.
        fresh=bpy.data.scenes.new('Copied ground authority-only native realization');previous=bpy.context.window.scene;bpy.context.window.scene=fresh
        try:
            with runtime.MutationGuard():drain(commit_steps(fresh,None,load_environment(self.scene),None,load_city(self.scene)))
            other=next(o for o in fresh.objects if o.get('bc_ground_copy'))
            self.assertIsNot(copied.data.materials[0],other.data.materials[0]);self.assertEqual(plan_value(generated),plan_value(load_environment_plan(fresh)))
            self.assertEqual([material_signature(m,{}) for m in copied.data.materials],[material_signature(m,{}) for m in other.data.materials])
        finally:bpy.context.window.scene=previous
    def test_explicit_acceptance_captures_actual_edited_image_and_subsequent_edits_still_detected(self):
        original,before,p=self.proposal();self.publish(p);copied=next(o for o in self.scene.objects if o.get('bc_ground_copy'));material=copied.data.materials[0]
        texture=next(n for group in material.node_tree.nodes if group.type=='GROUP' for n in group.node_tree.nodes if n.type=='TEX_IMAGE');image=texture.image
        first=digest(facts(copied));image.pixels[0]=.8;second=digest(facts(copied));self.assertNotEqual(first,second)
        accepted=accept_proposal(self.scene,copied);self.publish(accepted);self.assertEqual(second,digest(facts(copied)))
        ground=load_environment(self.scene).data['grounds'][p['ground_id']];key=ground['material_refs'][0];record=ground_resources.inputs(ground['extensions'][ground_resources.KEY],ground['material_refs'])[key]
        self.assertEqual('FILE',next(iter(record['graph']['images'].values()))['source_kind'])
        image.pixels[0]=.9;self.assertNotEqual(second,digest(facts(copied)));self.assertEqual(before,source_evidence(self.scene,original,include_resources=True))
    def test_resource_preview_source_metadata_change_and_partial_failure_restore_exact_ids_and_raw(self):
        original,before,p=self.proposal();material=original.data.materials[0]
        image=next(n.image for group in material.node_tree.nodes if group.type=='GROUP' for n in group.node_tree.nodes if n.type=='TEX_IMAGE');image['vendor']['future'][0]=9
        with self.assertRaisesRegex(ValueError,'변경'):p['validate']()
        image['vendor']['future'][0]=1;self.assertEqual(before,source_evidence(self.scene,original,include_resources=True))
        state=self.state();ids=inventory()
        for stage in ('BEFORE','PRECOMMIT','APPLY','PERSIST'):
            def fault(name):
                if name==stage:raise RuntimeError('Injected resource '+stage)
            apply=EnvironmentAdapter.apply;persist=EnvironmentAdapter.persist
            def faulty_apply(adapter,*args,**kwargs):
                result=apply(adapter,*args,**kwargs)
                if stage=='APPLY':raise RuntimeError('Injected resource APPLY')
                return result
            def faulty_persist(adapter,*args,**kwargs):
                result=persist(adapter,*args,**kwargs)
                if stage=='PERSIST':raise RuntimeError('Injected resource PERSIST')
                return result
            with patch.object(EnvironmentAdapter,'apply',faulty_apply),patch.object(EnvironmentAdapter,'persist',faulty_persist),self.assertRaisesRegex(RuntimeError,'Injected'):self.publish(p,fault=fault)
            self.assertEqual(state,self.state());self.assertEqual(ids,inventory());self.assertEqual(before,source_evidence(self.scene,original,include_resources=True))
        cancelled=Event();apply=EnvironmentAdapter.apply
        def after_apply(adapter,*args,**kwargs):result=apply(adapter,*args,**kwargs);cancelled.set();return result
        with patch.object(EnvironmentAdapter,'apply',after_apply),self.assertRaises(Exception):self.publish(p,cancelled=cancelled.is_set)
        self.assertEqual(state,self.state());self.assertEqual(ids,inventory())
    def test_existing_village_bundle_persistence_and_two_independent_ground_imports(self):
        from pathlib import Path
        import tempfile
        from building_creator.application.commands.village import group_existing,capture,merge
        from building_creator.blender.persistence import villages
        original,before,p=self.proposal();self.publish(p)
        env,city,vid=group_existing(load_environment(self.scene),load_city(self.scene),'Owned material ground village');self.publish({'environment':env,'city':city})
        preset=capture(env,city,vid,{});self.assertEqual('1.5.0',preset['version'])
        path=villages.write(Path(tempfile.gettempdir()).parent/'IndependentMaterialGround.bcvillage.json',preset);loaded,binding=villages.read(path)
        self.assertEqual(preset,loaded);raw=self.state();native=inventory()
        fresh=bpy.data.scenes.new('Independent copied ground imported twice');previous=bpy.context.window.scene;bpy.context.window.scene=fresh
        try:
            from building_creator.core.city import CityDocument
            a,c,bps,va=merge(EnvironmentDocument(),CityDocument(),loaded,[300,0,0])
            with runtime.MutationGuard():drain(commit_steps(fresh,None,a,None,c,bps))
            b,cb,bps,vb=merge(a,c,loaded,[500,0,0])
            with runtime.MutationGuard():drain(commit_steps(fresh,a,b,c,cb,bps))
            grounds=[o for o in fresh.objects if o.get('bc_ground_copy')];self.assertEqual(2,len(grounds));self.assertIsNot(grounds[0].data.materials[0],grounds[1].data.materials[0])
            expected=[material_signature(m,{}) for m in next(o for o in self.scene.objects if o.get('bc_ground_copy')).data.materials]
            for obj in grounds:self.assertEqual(expected,[material_signature(m,{}) for m in obj.data.materials])
            first=grounds[0].data.materials[0];second=grounds[1].data.materials[0];other=material_signature(second,{})
            first.node_tree.nodes.new('ShaderNodeRGB');self.assertEqual(other,material_signature(second,{}));self.assertNotEqual(other,material_signature(first,{}))
            self.assertEqual(raw,self.state());self.assertEqual(before,source_evidence(self.scene,original,include_resources=True))
        finally:bpy.context.window.scene=previous
