"""Focused brush ownership on independent copies and linked external grounds."""
from test_ground_modes import GroundModesIntegrationTests,source_evidence,load_environment,load_city,link_proposal,inventory
from building_creator.blender import vegetation_runtime as vr
from building_creator.core.vegetation import rows

class VegetationGroundTests(GroundModesIntegrationTests):
    def test_brush_on_editable_copy_preserves_external_source_and_copy_mesh(self):
        source=self.source();original=source_evidence(self.scene,source)
        proposal,obj=self.copy(source);mesh=obj.data.as_pointer();s=self.scene.bc_environment
        s.veg_ground_id=proposal['ground_id'];s.veg_action='ADD';s.veg_kind='ROCK';s.veg_radius=5
        p=vr.proposal(self.scene,[[100,0,0]]);self.assertTrue(p['report']['added']);self.publish(p)
        self.assertEqual(mesh,obj.data.as_pointer());self.assertEqual(original,source_evidence(self.scene,source))
        self.assertEqual('1.6.0',load_environment(self.scene).data['version'])
        self.assertEqual({},load_city(self.scene).data['placements'])

    def test_brush_on_link_keeps_original_and_external_is_explicitly_readonly(self):
        env,city,vid,bps=self.village();source=self.source(x=0);original=source_evidence(self.scene,source)
        desired,town,bindings=link_proposal(self.scene,env,city,vid,source)
        self.publish({'environment':desired,'city':town},external_bindings=bindings)
        gid=next(k for k,g in desired.data['grounds'].items() if g['kind']=='LINK');s=self.scene.bc_environment
        s.veg_ground_id=gid;s.veg_action='REMOVE';s.veg_radius=7
        p=vr.proposal(self.scene,[[0,0,0]]);self.assertTrue(p['report']['removed']);self.publish(p)
        self.assertEqual(original,source_evidence(self.scene,source));actual=load_environment(self.scene)
        for key in ('grounds','roads','sites','frames'):self.assertEqual(desired.data[key],actual.data[key])
        before=self.state();ids=inventory();s.veg_ground_id=next(k for k,g in actual.data['grounds'].items() if g['kind']=='EXTERNAL')
        with self.assertRaisesRegex(ValueError,'읽기 전용'):vr.proposal(self.scene,[[0,0,0]])
        self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
