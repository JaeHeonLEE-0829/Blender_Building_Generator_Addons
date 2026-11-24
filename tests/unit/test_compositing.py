from copy import deepcopy
import unittest

from building_creator.core.compositing import defaults,effects,preset,validate,required_inputs,recompose,PRESETS
from building_creator.core.values import new_id,digest
from building_creator.generators.compositing import compile_graph


def ready(config=None):
    c=deepcopy(config) if config is not None else defaults();c['enabled']=True
    for role in required_inputs(c):c['inputs'][role]={'image_id':new_id('cimg'),'sha256':'0'*64,'size':[16,16],'space':'SCENE_LINEAR','alpha':'PREMULTIPLIED' if role in ('FULL','BACKGROUND','EMISSION') else 'DATA'}
    return c


class CompositingTests(unittest.TestCase):
    def test_neutral_preserves_exact_hdr_transparency_volume_and_negative_residual(self):
        bg=[.3,.2,.1,.5]
        for full,t in (([8.,2.,.2,1.],[0.,0.,0.]),([.21,.18,.07,.8],[.4,.2,.6]),([.2,.19,.18,.9],[.1,.1,.1]),([0.,0.,0.,0.],[0.,0.,0.])):
            self.assertEqual(full,recompose(bg,bg,full,t))
        self.assertEqual([1.3,.4,.2,.4],recompose([.2,.2,.2,.5],[.4,.4,.4,.5],[1.2,.3,.1,.4],[.5,.5,.5]))

    def test_foreground_residual_and_alpha_do_not_get_background_correction_twice(self):
        bg=[.2,.4,.6,1.];correct=[.4,.8,1.2,1.];full=[2.1,.3,.4,1.];t=[.5,.25,.1]
        result=recompose(bg,correct,full,t)
        for i in range(3):self.assertAlmostEqual(full[i]-t[i]*bg[i],result[i]-t[i]*correct[i])
        self.assertEqual(1.,result[3]);self.assertEqual([.1,.2,.3,1.],recompose([0.,0.,0.,0.],[.2,.4,.6,1.],[0.,0.,0.,.5],[.5,.5,.5]))

    def test_missing_background_is_blocked_instead_of_promoting_to_global(self):
        c=defaults();c.update(enabled=True,mode='COMBINED');c['background']['color']['ev']=1
        with self.assertRaisesRegex(ValueError,'배경 전용'):validate(c)
        c=ready();c['background']['fog']['enabled']=True
        with self.assertRaisesRegex(ValueError,'BG_DEPTH'):validate(c)

    def test_domain_role_alpha_and_nonfinite_controls_are_strict(self):
        c=ready();c['inputs']['BACKGROUND']['size']=[8,16]
        with self.assertRaisesRegex(ValueError,'해상도'):validate(c)
        c=ready();c['inputs']['TRANSMITTANCE']['alpha']='PREMULTIPLIED'
        with self.assertRaisesRegex(ValueError,'알파 의미'):validate(c)
        for value in (float('nan'),float('inf'),True,100.):
            c=ready();c['background']['color']['ev']=value
            with self.assertRaises(ValueError):validate(c)

    def test_all_presets_compile_with_stable_ids_order_and_no_authority_mutation(self):
        owner=new_id('look')
        for name in PRESETS:
            c=ready(preset(name));raw=deepcopy(c);graph=compile_graph(owner,c);second=compile_graph(owner,c)
            self.assertEqual(graph,second);self.assertEqual(raw,c);self.assertEqual(len(graph['nodes']),len({v['node_id'] for v in graph['nodes']}));self.assertEqual(['BACKGROUND','VFX_BODY_TRANSMISSION_EMISSION','GLOBAL','OUTPUT_COLOR_MANAGEMENT'],graph['order'])
            if name=='NEUTRAL':self.assertEqual(2,len(graph['nodes']))

    def test_opaque_controls_survive_presets_without_enabling_effects(self):
        c=defaults();c['background']['color']['future']={'keep':[1,False]};c['background']['paint']['future']=9;c['extensions']['future']='retained';raw=deepcopy(c)
        updated=preset('NEUTRAL',c);self.assertEqual(c,raw);self.assertEqual(c['background']['color']['future'],updated['background']['color']['future']);self.assertEqual(9,updated['background']['paint']['future']);self.assertEqual(c['extensions'],updated['extensions']);self.assertEqual(2,len(compile_graph(new_id('look'),ready(updated))['nodes']))

    def test_foreign_glow_defaults_and_explicit_warning_and_global_paint_scope(self):
        c=preset('REALISTIC_NIGHT',external_glow=True);self.assertFalse(c['background']['glow']['enabled'])
        c['global']['glow']['enabled']=True;c['global']['paint']['enabled']=True;g=compile_graph(new_id('look'),ready(c))
        self.assertIn('EXTERNAL_AND_BC_GLOW',g['warnings']);self.assertIn('GLOBAL_PAINT_AFFECTS_VFX',g['warnings'])


class CompositingLookAuthorityTests(unittest.TestCase):
    def test_composition_only_never_adopts_or_generates_default_lighting(self):
        from building_creator.core.scene_look import SceneLookDocument
        original=SceneLookDocument();raw=original.dumps();doc=original.composite(ready(),lighting_active=False)
        self.assertEqual('1.7.0',doc.data['version']);self.assertEqual(['LOOK_COMPOSITOR'],[c.geometry_value('kind') for c in doc.plan().components]);self.assertEqual(original.building_id,doc.building_id);self.assertEqual(raw,original.dumps())
        restored=doc.composite({'enabled':False},lighting_active=False);self.assertFalse(restored.data['active']);self.assertFalse(restored.plan().components)

    def test_lighting_edits_and_restore_preserve_independent_compositor(self):
        from building_creator.core.scene_look import SceneLookDocument
        doc=SceneLookDocument().composite(ready(),lighting_active=False);part=doc.plan().components[0];night=doc.preset('NIGHT');self.assertEqual(3,len(night.plan().components));self.assertEqual(part.hash,night.plan().by_id[part.component_id].hash)
        light=night.controls({'sun_energy':4.});self.assertEqual('1.7.0',light.data['version']);self.assertEqual(doc.data['compositing'],light.data['compositing']);restored=light.restore_lighting();self.assertTrue(restored.data['active']);self.assertEqual([part.component_id],list(restored.plan().by_id))

    def test_opaque_disabled_legacy_fields_survive_explicit_upgrade_and_presets(self):
        from building_creator.core.scene_look import SceneLookDocument
        original=SceneLookDocument().edited(lambda d:d['compositing'].update(future={'keep':[1,False]}));raw=original.dumps();doc=original.composite(ready(),lighting_active=False)
        self.assertEqual(original.data['compositing']['future'],doc.data['compositing']['future']);self.assertEqual(raw,original.dumps());self.assertEqual(doc.dumps(),SceneLookDocument.loads(doc.dumps()).dumps())

    def test_actual_224_reader_keeps_new_look_readonly_and_legacy_plan_identical(self):
        from pathlib import Path
        import zipfile
        from building_creator.core.scene_look import SceneLookDocument
        archive=Path(__file__).resolve().parents[2]/'dist/building_creator-0.8.224.zip'
        with zipfile.ZipFile(archive) as z:code=z.read('building_creator/core/scene_look.py')
        scope={'__name__':'actual_224_look_reader'};exec(compile(code,'actual224ZIP/core/scene_look.py','exec'),scope);old=scope['SceneLookDocument'];doc=SceneLookDocument().composite(ready(),lighting_active=False);copy=old.loads(doc.dumps());self.assertTrue(copy.read_only);self.assertEqual(doc.dumps(),copy.dumps())
        with self.assertRaises(ValueError):copy.plan()
        legacy=old();current=SceneLookDocument.loads(legacy.dumps());self.assertEqual(legacy.plan(),current.plan());self.assertEqual(legacy.dumps(),current.dumps())


if __name__=='__main__':unittest.main()
