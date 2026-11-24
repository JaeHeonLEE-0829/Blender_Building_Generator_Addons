from copy import deepcopy
import unittest
from unittest.mock import patch
from test_material_resources import graph
from building_creator.application.commands import ground_resources as ground,material_resources as materials


class GroundMaterialResources(unittest.TestCase):
    def record(self,label):
        value=graph();value['material']['custom']['vendor']={'keep':label};return materials.record(value)
    def test_pure_storage_deduplicates_content_without_merging_editable_reference_ids(self):
        record=self.record('original');source={'groundmat_A':record,'groundmat_B':record};before=deepcopy(source)
        with patch.dict('sys.modules',{'bpy':None}):value=ground.make(['groundmat_A','','groundmat_B','groundmat_A'],source)
        self.assertEqual(1,len(value['records']));self.assertEqual(2,len(value['bindings']));self.assertEqual(before,source)
        result=ground.inputs(value,['groundmat_A','','groundmat_B']);result['groundmat_A']['graph']['material']['custom']['vendor']['keep']='caller copy'
        self.assertEqual(before,source);self.assertEqual(record,value['records'][record['sha256']])
    def test_explicit_recapture_retains_history_and_unknown_container_fields(self):
        old=self.record('old');fresh=self.record('fresh');previous=ground.make(['groundmat_A'],{'groundmat_A':old});previous['vendor']={'opaque':['groundmat_A',1]};before=deepcopy(previous)
        result=ground.make(['groundmat_A'],{'groundmat_A':fresh},previous)
        self.assertEqual(before,previous);self.assertEqual(previous['vendor'],result['vendor']);self.assertEqual(2,len(result['records']));self.assertEqual(fresh['sha256'],result['bindings']['groundmat_A'])
    def test_missing_extra_or_corrupted_resources_block_without_fallback(self):
        record=self.record('original');value=ground.make(['groundmat_A'],{'groundmat_A':record})
        for refs in ([],['groundmat_B'],['groundmat_A','groundmat_B']):
            with self.assertRaises(ValueError):ground.validate(value,refs)
        bad=deepcopy(value);bad['bindings']['groundmat_A']='missing'
        with self.assertRaisesRegex(ValueError,'missing'):ground.validate(bad,['groundmat_A'])
        bad=deepcopy(value);bad['records'][record['sha256']]['graph']['material']['custom']['edited']=True
        with self.assertRaisesRegex(ValueError,'hash'):ground.validate(bad,['groundmat_A'])
    def test_future_container_cannot_be_silently_rewritten(self):
        value={'version':'9.0.0','bindings':{},'records':{},'future':{'keep':True}};before=deepcopy(value)
        with self.assertRaisesRegex(ValueError,'version'):ground.make([],{},value)
        self.assertEqual(before,value)
    def test_malformed_container_and_import_map_have_explicit_validation_errors(self):
        for value in ([],1,'opaque'):
            with self.assertRaises(ValueError):ground.make([],{},value)
            with self.assertRaises(ValueError):ground.remap(value,{})
        with self.assertRaises(ValueError):ground.remap(ground.make([],{}),[])
    def test_import_remaps_only_known_reference_keys_and_keeps_opaque_shader_values(self):
        record=self.record('groundmat_A');value=ground.make(['groundmat_A','groundmat_B'],{'groundmat_A':record,'groundmat_B':record});value['vendor']={'opaque':'groundmat_A'};before=deepcopy(value)
        result=ground.remap(value,{'groundmat_A':'groundmat_newA','groundmat_B':'groundmat_newB'})
        self.assertEqual(before,value);self.assertEqual(value['records'],result['records']);self.assertEqual(value['vendor'],result['vendor']);self.assertEqual({'groundmat_newA','groundmat_newB'},set(result['bindings']))
        for mapping in ({'groundmat_A':'only_one'},{'groundmat_A':'same','groundmat_B':'same'}):
            with self.assertRaises(ValueError):ground.remap(value,mapping)
    def test_owned_MESH_ground_bundle_remaps_only_local_bindings_across_independent_imports(self):
        from test_ground_modes import grid
        from building_creator.core.environment import EnvironmentDocument
        from building_creator.core.city import CityDocument
        from building_creator.application.commands.ground import copy_surface
        from building_creator.application.commands.village import group_existing,capture,merge
        from building_creator.generators.environment import EnvironmentGenerator
        record=self.record('groundmat_A');resources=ground.make(['groundmat_A'],{'groundmat_A':record});resources['vendor']={'opaque':'groundmat_A'}
        e,c,gid=copy_surface(EnvironmentDocument(),CityDocument(),grid(),['groundmat_A'],resources=resources);e,c,vid=group_existing(e,c,'Owned copied ground')
        raw=e.dumps();preset=capture(e,c,vid,{});self.assertEqual('1.5.0',preset['version']);self.assertEqual(raw,e.dumps())
        first,town,_,a=merge(EnvironmentDocument(),CityDocument(),preset,[100,0,0]);both,town,_,b=merge(first,town,preset,[200,0,0])
        selected=[g for g in both.data['grounds'].values() if g['kind']=='MESH'];self.assertEqual(2,len(selected));self.assertNotEqual(selected[0]['material_refs'],selected[1]['material_refs'])
        for g in selected:
            value=g['extensions'][ground.KEY];self.assertEqual(resources['records'],value['records']);self.assertEqual(resources['vendor'],value['vendor']);ground.validate(value,g['material_refs'])
        self.assertEqual(raw,e.dumps());before=both.dumps();self.assertEqual(EnvironmentGenerator().generate(both),EnvironmentGenerator().generate(both));self.assertEqual(before,both.dumps())
        from pathlib import Path
        import zipfile
        archive=Path(__file__).resolve().parents[2]/'.local/environment-v1/full-goal-20261025/material-graph-072d-final/building_creator-0.8.45.zip'
        with zipfile.ZipFile(archive) as z:code=z.read('building_creator/core/environment.py').decode('utf8')
        namespace={'__name__':'legacy_environment_reader'};exec(compile(code,'actual045environment','exec'),namespace)
        legacy=namespace['EnvironmentDocument'].loads(raw);self.assertTrue(legacy.read_only);self.assertEqual(raw,legacy.dumps())
        with self.assertRaisesRegex(ValueError,'지원하지'):legacy.edited(lambda d:d.update(seed=7))
        bad=deepcopy(preset);bad['version']='1.4.0'
        with self.assertRaises(ValueError):merge(EnvironmentDocument(),CityDocument(),bad,[100,0,0])
