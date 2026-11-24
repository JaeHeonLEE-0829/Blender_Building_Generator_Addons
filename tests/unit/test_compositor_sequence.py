from copy import deepcopy
import unittest

from building_creator.core.compositor_sequence import frame_numbers,completed_frames,assemble,frame_config
from building_creator.core.compositing import validate
from building_creator.core.scene_look import SceneLookDocument
from building_creator.generators.compositing import compile_graph
from building_creator.core.values import new_id
from test_compositing_prepared import config


def results():
    base=config();out=[]
    for frame in (1,3,5):
        settings=deepcopy(base);settings['capture']['frame']=frame
        out.append({'frame':frame,'settings':settings,'extensions':{'vendor':{'keep':[1,2]}}})
    return out


class CompositorSequenceTests(unittest.TestCase):
    def test_explicit_range_including_negative_and_nonunit_step(self):
        self.assertEqual([-3,-1,1,3],list(frame_numbers(-3,4,2)))
        self.assertEqual([20],list(frame_numbers(20,20)))
        for args in ((True,3,1),(1,3,0),(3,1,1),(1,3,1.)):
            with self.assertRaises(ValueError):frame_numbers(*args)

    def test_completion_order_does_not_change_ids_or_unknown_data(self):
        records=results();before=deepcopy(records)
        actual=completed_frames(1,5,2,list(reversed(records)))
        self.assertEqual(records,actual);self.assertEqual(records,before)
        actual[0]['extensions']['vendor']['keep'].append(3);self.assertEqual(records,before)

    def test_partial_duplicate_unrequested_or_wrong_frame_cannot_publish(self):
        records=results()
        for rows in (records[:2],records+[records[0]],records+[dict(records[0],frame=2)]):
            with self.assertRaises(ValueError):completed_frames(1,5,2,rows)
        records[0]['settings']['capture']['frame']=2
        with self.assertRaisesRegex(ValueError,'실제 완료 프레임'):completed_frames(1,5,2,records)
        with self.assertRaisesRegex(ValueError,'누락 합계'):completed_frames(0,10**50,1,[])

    def test_frame_domain_target_and_actual_input_validation_are_reused(self):
        for change in (lambda c:c['capture'].update(engine='CYCLES'),lambda c:c['capture'].update(layer='Other'),lambda c:c['capture'].update(output_scene_id=new_id('cscene')),lambda c:c['capture'].update(subframe=.25),lambda c:c['inputs'].pop('FULL'),lambda c:c.update(prepared_tail={})):
            records=results();change(records[1]['settings']);before=deepcopy(records)
            with self.assertRaises(ValueError):completed_frames(1,5,2,records)
            self.assertEqual(before,records)

    def series(self):
        records=results()
        for row in records:row['settings']['prepared_tail']['tree_id']=new_id('ctail')
        return assemble(records[0]['settings'],1,5,2,records,source_set_id=new_id('cset'),source_frame=20,frame_rate={'fps':24,'fps_base':1.001})

    def test_one_manifest_derives_frames_without_duplicate_control_authority(self):
        series=self.series();before=deepcopy(series);validate(series)
        self.assertEqual({},series['inputs']);self.assertEqual({},series['prepared_tail'])
        series['background']['color']['ev']=1.
        for frame in (1,3,5):
            cfg=frame_config(series,frame);validate(cfg);self.assertEqual(frame,cfg['capture']['frame']);self.assertEqual(1.,cfg['background']['color']['ev'])
        with self.assertRaisesRegex(ValueError,'추측'):frame_config(series,2)
        self.assertEqual(before['sequence'],series['sequence'])
        broken=deepcopy(series);broken['inputs']=frame_config(series,1)['inputs']
        with self.assertRaisesRegex(ValueError,'병렬'):validate(broken)

    def test_frame_order_and_new_ids_do_not_change_frame_scoped_graph_roles(self):
        series=self.series();owner=new_id('look');graph=compile_graph(owner,series)
        shuffled=deepcopy(series);shuffled['sequence']['frames'].reverse()
        self.assertEqual(graph,compile_graph(owner,shuffled));self.assertEqual([1,3,5],[r['frame'] for r in graph['frames']])
        identifiers=[]
        for row in graph['frames']:
            self.assertEqual(row['graph'],compile_graph(owner,frame_config(series,row['frame'])))
            identifiers.append({n['node_id'] for stage in row['graph']['stages'].values() for n in stage['nodes']})
        self.assertFalse(identifiers[0]&identifiers[1]);self.assertFalse(identifiers[1]&identifiers[2])

    def test_unknown_rows_survive_controls_and_block_replacement(self):
        series=self.series();series['sequence']['frames'][0]['future']={'preserve':[1,2,3]}
        doc=SceneLookDocument().composite(series,lighting_active=False);raw=doc.dumps()
        updated=doc.composite({'global':{'color':{'ev':1.}}},lighting_active=False)
        self.assertEqual('1.7.0',doc.data['version']);self.assertEqual(doc.data['compositing']['sequence'],updated.data['compositing']['sequence']);self.assertEqual(raw,doc.dumps())
        with self.assertRaisesRegex(ValueError,'미지 데이터'):doc.composite({'sequence':{}},lighting_active=False)
        future=deepcopy(doc.data);future['compositing']['sequence']['version']=2
        opaque=SceneLookDocument(future);self.assertTrue(opaque.read_only);self.assertEqual(future,opaque.data)

    def test_missing_bad_identity_and_unknown_settings_are_not_silently_accepted(self):
        series=self.series()
        for change in (lambda s:s['sequence']['frames'].pop(),lambda s:s['sequence']['frames'][0].update(source_set_id=new_id('cset')),lambda s:s['sequence']['frames'][1]['prepared_tail'].update(tree_id=s['sequence']['frames'][0]['prepared_tail']['tree_id'])):
            broken=deepcopy(series);change(broken)
            with self.assertRaises(ValueError):validate(broken)
        records=results();records[0]['settings']['unknown']={'keep':True}
        with self.assertRaisesRegex(ValueError,'미지 데이터'):assemble(records[0]['settings'],1,5,2,records,source_set_id=new_id('cset'),source_frame=1)

    def test_actual_previous_reader_keeps_new_document_readonly(self):
        from pathlib import Path
        import zipfile
        doc=SceneLookDocument().composite(self.series(),lighting_active=False)
        with zipfile.ZipFile(Path(__file__).resolve().parents[2]/'dist/building_creator-0.8.250.zip') as archive:code=archive.read('building_creator/core/scene_look.py')
        scope={'__name__':'actual250_scene_look'};exec(compile(code,'actual250ZIP/core/scene_look.py','exec'),scope)
        old=scope['SceneLookDocument'].loads(doc.dumps());self.assertTrue(old.read_only);self.assertEqual(doc.dumps(),old.dumps())
