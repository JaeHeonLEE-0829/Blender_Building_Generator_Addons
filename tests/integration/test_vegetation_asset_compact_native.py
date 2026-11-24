"""Explicit static prototype Asset copies through the existing transaction."""
from pathlib import Path
import unittest
import os,json,time
import bpy
from building_creator.blender import runtime
from building_creator.blender.adapters.environment import load_environment,load_environment_plan
from building_creator.blender.adapters.city import load_city
from building_creator.blender.village_runtime import verify_capture,commit_steps,inventory
from building_creator.blender.vegetation_resources import capture,verify
from building_creator.application.commands import vegetation_resources as resources,village
from building_creator.core.environment import EnvironmentDocument
from building_creator.core.city import CityDocument


class CompactVegetationAssetsNative(unittest.TestCase):
    def test_compact_packet_preserves_typed_native_data_and_world_placement(self):
        started=time.perf_counter()
        def note(phase):
            root=os.environ.get('BC_TEST_EVIDENCE_DIR')
            if root:
                with (Path(root)/'phases.jsonl').open('a',encoding='utf8') as out:out.write(json.dumps({'phase':phase,'seconds_observation_only':time.perf_counter()-started})+'\n')
        note('START')
        path=Path(r'D:/BuildingCreatorDevelopment/full-goal-20261025/active-evidence/vegetation-prototype-audit-085/ui-native/PreservedNativeEdit.blend');self.assertTrue(path.is_file());bpy.ops.wm.open_mainfile(filepath=str(path));source=bpy.data.scenes['BC prototype save085'];env=load_environment(source);city=load_city(source);vid=next(iter(env.data['villages']));raw=tuple(source.get(k) for k in ('bc_environment_document','bc_city_document','bc_environment_plan'));ids=inventory()
        source_group=next(g for g in bpy.data.node_groups if g.get('bc_environment_scatter')=='ANIME:6:base4');source_collection=next(n.inputs['Collection'].default_value for n in source_group.nodes if n.bl_idname=='GeometryNodeCollectionInfo');source_objects=sorted(source_collection.objects,key=lambda o:o.name)
        source_group['future_float']=1.0;source_collection['future_float']=1.0;source_group.nodes[0]['future_float']=1.0;source_objects[30]['future_float']=1.0;source_objects[30].data['future_float']=2.0;source_objects[30]['future_prototype']={'keep':[19,23]};attr=source_objects[30].data.attributes.new('future_float','FLOAT','POINT');attr.data[0].value=.375;separate=source_objects[31].data.materials[0].copy();source_objects[31].data.materials[0]=separate;ids=inventory()
        copied,check=capture(source,env,vid);verify_capture(source,env,city,vegetation_copy_check=check);self.assertEqual(raw,tuple(source.get(k) for k in ('bc_environment_document','bc_city_document','bc_environment_plan')));self.assertEqual(ids,inventory());self.assertFalse(copied.read_only);self.assertEqual('1.30.0',copied.data['version']);note('CAPTURE_VERIFIED');self.assertTrue(all(cfg['extensions'][resources.KEY]['version']=='3.0.0' for cfg in copied.data['vegetation'].values()))
        preset=village.capture(copied,city,vid,{});note('PRESET_CAPTURED');
        evidence=os.environ.get('BC_TEST_EVIDENCE_DIR')
        if evidence:
            from building_creator.core.values import canonical_json
            (Path(evidence)/'captured.bcvillage.json').write_text(canonical_json(preset),encoding='utf8')
        a,ac,_,av=village.merge(EnvironmentDocument(),CityDocument(),preset,[0,0,0]);note('FIRST_MERGE');b,bc,_,bv=village.merge(a,ac,preset,[100,0,0]);note('SECOND_MERGE');target=bpy.data.scenes.new('Copied vegetation import');bpy.context.window.scene=target;before=inventory();target_raw=tuple(target.get(k) for k in ('bc_environment_document','bc_city_document','bc_environment_plan'))
        def fault(phase):
            if phase=='PRECOMMIT':raise RuntimeError('Injected copied vegetation PRECOMMIT')
        with runtime.MutationGuard(),self.assertRaisesRegex(Exception,'Injected copied vegetation PRECOMMIT'):
            for _ in commit_steps(target,None,b,None,bc,fault=fault):pass
        self.assertEqual(before,inventory());self.assertEqual(target_raw,tuple(target.get(k) for k in ('bc_environment_document','bc_city_document','bc_environment_plan')));note('PRECOMMIT_ROLLBACK_VERIFIED')
        with runtime.MutationGuard():
            for _ in commit_steps(target,None,b,None,bc):pass
        verify_capture(target,load_environment(target),load_city(target));note('TWO_IMPORTS_APPLIED_VERIFIED');
        if evidence:bpy.ops.wm.save_as_mainfile(filepath=str(Path(evidence)/'CopiedVegetation.blend'))
        gids=[g for g,s in b.data['vegetation'].items()];self.assertEqual(2,len(gids));collections=[]
        for gid in gids:
            settings=b.data['vegetation'][gid];ref=resources.reference(settings,gid,'ANIME')['vegetation_resources'];key=resources.scoped_key('ANIME',settings['resource_version'],settings['resource_base'],ref);group=next(g for g in bpy.data.node_groups if g.get('bc_environment_scatter')==key);collections.append(next(n.inputs['Collection'].default_value for n in group.nodes if n.bl_idname=='GeometryNodeCollectionInfo'))
        first=sorted(collections[0].objects,key=lambda o:o.name)[30];second=sorted(collections[1].objects,key=lambda o:o.name)[30];self.assertIsNot(first.data,second.data);self.assertEqual([tuple(v.co) for v in first.data.vertices],[tuple(v.co) for v in second.data.vertices]);vertex=first.data.vertices[0];original=vertex.co.copy();other=[tuple(v.co) for v in second.data.vertices]
        from building_creator.blender.mesh_layers import snapshot
        for collection in collections:
            aliases={};opposite={};self.assertIs(type(collection['future_float']),float);self.assertEqual(1.0,collection['future_float'])
            for src,obj in zip(source_objects,sorted(collection.objects,key=lambda o:o.name)):
                self.assertEqual([tuple(v.co) for v in src.data.vertices],[tuple(v.co) for v in obj.data.vertices]);self.assertEqual(snapshot(src.data),snapshot(obj.data))
                if src.data.has_custom_normals:self.assertEqual([tuple(n.vector) for n in src.data.corner_normals],[tuple(n.vector) for n in obj.data.corner_normals])
                for source_slot,slot in zip(src.material_slots,obj.material_slots):
                    key=source_slot.material.as_pointer();pointer=slot.material.as_pointer()
                    if key in aliases:self.assertEqual(aliases[key],pointer)
                    if pointer in opposite:self.assertEqual(opposite[pointer],key)
                    aliases[key]=pointer;opposite[pointer]=key
            from building_creator.blender.adapters.restoration import value
            self.assertEqual({'keep':[19,23]},value(sorted(collection.objects,key=lambda o:o.name)[30]['future_prototype']));self.assertIs(type(sorted(collection.objects,key=lambda o:o.name)[30]['future_float']),float);self.assertIs(type(sorted(collection.objects,key=lambda o:o.name)[30].data['future_float']),float)
        for gid in gids:
            frame=b.data['frames'][b.data['grounds'][gid]['frame_id']];matches=[o for o in target.objects if str(o.get('bc_environment_component','')) in {e.component_id for e in load_environment_plan(target).components if e.component['semantic'].startswith('scatter:'+gid+':')}];self.assertTrue(matches);self.assertTrue(all(list(o.location)==frame['origin'] for o in matches))
            key=resources.scoped_key('ANIME',6,4,resources.reference(b.data['vegetation'][gid],gid,'ANIME')['vegetation_resources']);group=next(g for g in bpy.data.node_groups if g.get('bc_environment_scatter')==key);self.assertIs(type(group['future_float']),float);self.assertIs(type(group.nodes[0]['future_float']),float)
        self.assertIsNot(first.material_slots[0].material,second.material_slots[0].material)
        try:
            first['future_float']=1
            with self.assertRaisesRegex(ValueError,'실제 직접 수정'):verify_capture(target,load_environment(target),load_city(target))
        finally:first['future_float']=1.0
        try:
            vertex.co.x+=.01;first.data.update()
            with self.assertRaisesRegex(ValueError,'실제 직접 수정'):verify_capture(target,load_environment(target),load_city(target))
            self.assertEqual(other,[tuple(v.co) for v in second.data.vertices])
        finally:vertex.co=original;first.data.update()
        node=first.material_slots[0].material.node_tree.nodes[0]
        try:
            node['future_opaque']={'keep':[13,17]}
            with self.assertRaisesRegex(ValueError,'실제 직접 수정'):verify_capture(target,load_environment(target),load_city(target))
        finally:del node['future_opaque']
        verify_capture(target,load_environment(target),load_city(target));self.assertEqual(raw,tuple(source.get(k) for k in ('bc_environment_document','bc_city_document','bc_environment_plan')));note('COMPLETE')
