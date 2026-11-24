from pathlib import Path
import unittest,sys,json,hashlib
from unittest.mock import patch
import bpy
from building_creator.blender import environment_runtime
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter,facts
from building_creator.blender.adapters.city import load_city
from building_creator.blender.village_runtime import inventory,commit_steps
from building_creator.operators import facilities
from building_creator.validation.reconciliation import reconcile
from building_creator.application.services.transaction import Cancelled,TransactionFailure

E=Path(r'D:\BuildingCreatorDevelopment\full-goal-20261025\active-evidence\compositing-bundle')

class BenchSupportNative(unittest.TestCase):
    def setUp(self):
        self._prev_dev_regions=environment_runtime._development_regions
        bpy.ops.wm.open_mainfile(filepath=str(E/'ui-landscape-villages-271/Landscapes.blend'))
        self.sc=bpy.data.scenes['Green isolated creation'];environment_runtime._development_regions=frozenset(('GREEN','INDUSTRIAL'))
        self.e=load_environment(self.sc);self.fid=next(fid for fid,v in self.e.data['facilities'].items() if v['asset_kind']=='BENCH')
        entry=next(x for x in load_environment_plan(self.sc).components if x.component['semantic']=='facility:'+self.fid)
        self.obj=next(o for o in EnvironmentAdapter(self.sc).objects(self.e.building_id) if o.get('bc_environment_component')==entry.component_id)
        self.s=self.sc.bc_environment;self.s.facility_action='MOVE';self.s.facility_selection_id=self.fid
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='LOAD'));self.s.facility_upgrade_asset=True

    def tearDown(self):facilities.cancel_all();environment_runtime._development_regions=self._prev_dev_regions

    def snapshot(self):
        return (tuple(self.sc.get(k) for k in ('bc_environment_document','bc_environment_plan','bc_city_document','bc_city_plan')),inventory(),EnvironmentAdapter(self.sc).snapshot_signature(self.e.building_id))

    def preview(self):
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='PREVIEW'))
        q=facilities._drafts[self.sc.as_pointer()]['proposal'];self.assertFalse(q['blocked'],q['report']['reasons']);return q

    def test_actual_mesh_QA_explicit_upgrade_cancel_failure_and_preservation(self):
        root=Path(r'C:\Users\pllop\Documents\Codex\2026-11-13\https-github-com-el4cteo-blender-skills\.agents\skills/blender-asset-qa/scripts')
        # The exact v1.2.0 script was read and inspected before adoption; fail
        # rather than silently substituting a different verification algorithm.
        self.assertEqual('37d01051f98fdafd3a9f13f7525804174c68a7bacb446d5bd5b2f43fc2785cca',hashlib.sha256((root/'qa_check.py').read_bytes()).hexdigest())
        sys.path.insert(0,str(root));import qa_check
        before=self.snapshot();old=qa_check.run(objects=[self.obj.name],profile='render');self.assertEqual(2,len(old['floating']));self.assertFalse(old['pass']);self.assertEqual(before,self.snapshot())
        old_mesh=self.obj.data;self.preview();self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='CANCEL'));self.assertEqual(before,self.snapshot())
        q=self.preview();old_env=load_environment(self.sc);old_city=load_city(self.sc);changed=[]
        def cancelled():
            if self.obj.data!=old_mesh:changed.append(True)
            return bool(changed)
        with self.assertRaises(TransactionFailure) as caught:
            for _ in commit_steps(self.sc,old_env,q['environment'],old_city,q['city'],cancelled=cancelled):pass
        self.assertIsInstance(caught.exception.__cause__,Cancelled)
        self.assertTrue(changed);self.assertEqual(before,self.snapshot());facilities.cancel_all()
        self.preview()
        from building_creator.blender.adapters.environment_city import EnvironmentCityAdapter
        original=EnvironmentCityAdapter.persist
        def fail(adapter,*a,**kw):original(adapter,*a,**kw);raise RuntimeError('BENCH upgrade persist fault')
        with patch.object(EnvironmentCityAdapter,'persist',fail):self.assertEqual({'CANCELLED'},bpy.ops.building_creator.facility_edit(action='APPLY'))
        self.assertEqual(before,self.snapshot());self.preview();self.assertEqual({'FINISHED'},bpy.ops.building_creator.facility_edit(action='APPLY'))
        after=load_environment(self.sc);self.assertEqual('1.0.1',after.data['facilities'][self.fid]['asset_binding']['asset_version'])
        self.assertEqual(set(self.e.data['facilities']),set(after.data['facilities']));self.assertEqual(self.e.data['vegetation'],after.data['vegetation']);self.assertEqual(self.e.data['sites'],after.data['sites']);self.assertEqual(self.e.data['fences'],after.data['fences']);self.assertEqual(self.e.data['roads'],after.data['roads'])
        new=qa_check.run(objects=[self.obj.name],profile='render');self.assertTrue(new['pass'],new['errors']);self.assertFalse(new['floating'])
        self.assertEqual([],reconcile(load_environment_plan(self.sc),EnvironmentAdapter(self.sc).bindings(after.building_id)))
        O=Path(sys.argv[sys.argv.index('--')+1]);(O/'native-bench-QA.json').write_text(json.dumps({'before':old,'after':new,'old_file_not_rewritten':True},ensure_ascii=False,indent=2),encoding='utf8')

    def test_direct_geometry_edit_still_blocks_upgrade(self):
        vertex=self.obj.data.vertices[0];position=tuple(vertex.co);vertex.co.x+=.013
        try:
            self.assertEqual({'CANCELLED'},bpy.ops.building_creator.facility_edit(action='PREVIEW'))
            self.assertIn('직접',self.s.message)
        finally:vertex.co=position
