from copy import deepcopy
import unittest
from building_creator.assets.living import resolve
from building_creator.generators.living import geometry
from building_creator.core.values import digest,stable_id

LEGACY={'asset_id':stable_id('ast','living-prop-v1','BENCH'),'asset_version':'1.0.0','binding_mode':'EXACT'}

class BenchSupportTests(unittest.TestCase):
    def test_immutable_legacy_and_every_new_seat_slat_contacts_cross_rail(self):
        old=resolve('BENCH',LEGACY);new=resolve('BENCH')
        self.assertEqual('674ed8b041a8fb8cc735aaab5cc207445bbc87749816cb965db7388fb476a21e',old['binding']['content_hash'])
        self.assertEqual('f90276944bd42859b0df8bc41db1b28c8ec9baedd62032cb16237e9261be5016',digest(geometry('BENCH',old['binding'])))
        self.assertEqual('1.0.1',new['binding']['asset_version'])
        for k in ('dimensions','anchors','ports','clearance','size_range'):self.assertEqual(old[k],new[k])
        actual=geometry('BENCH');self.assertEqual(digest(actual),digest(geometry('BENCH')))
        # Each full-depth transverse rail reaches every seat slat, including
        # the two central slats which had no physical support in immutable v1.
        # Native island/contact QA separately examines the realized mesh.
        for x in (-.65,.65):
            rail=[p for p in actual['vertices'] if abs(p[0]-x)<.026 and -.301<=p[1]<=.291 and .38<p[2]<.431]
            self.assertTrue(rail)
            for i in range(5):
                lo=-.29+i*.11;hi=lo+.09
                self.assertLessEqual(min(p[1] for p in rail),lo)
                self.assertGreaterEqual(max(p[1] for p in rail),hi)
                self.assertGreater(max(p[2] for p in rail),.42)

    def test_upgrade_is_explicit_retains_user_data_scope_and_protection(self):
        from test_facilities import fixture,FLAT
        from building_creator.application.commands.facilities import propose
        e,c,v,r=fixture();q=propose(e,c,r,'CREATE',kind='BENCH',position=[20,30],surface_triangles=FLAT);fid=q['report']['facility_id']
        e=q['environment'].edited(lambda d:d['facilities'][fid].update(asset_binding={**resolve('BENCH',LEGACY)['binding'],'future_binding':{'keep':True}},future={'keep':[1,2]},extensions={'user':{'retain':False}}))
        original=e.dumps();same=propose(e,c,r,'MOVE',facility_id=fid,position=[20.125,30],surface_triangles=FLAT)
        self.assertEqual(e.data['facilities'][fid]['asset_binding'],same['report']['after']['asset_binding'])
        new=propose(e,c,r,'MOVE',facility_id=fid,position=[20,30],surface_triangles=FLAT,upgrade_asset=True);self.assertFalse(new['blocked'],new['report']['reasons'])
        before=deepcopy(e.data['facilities'][fid]);after=deepcopy(new['report']['after'])
        self.assertEqual('1.0.1',after['asset_binding']['asset_version']);self.assertEqual({'keep':True},after['asset_binding']['future_binding'])
        before.pop('asset_binding');after.pop('asset_binding');self.assertEqual(before,after);self.assertEqual(original,e.dumps());self.assertEqual(c.dumps(),new['city'].dumps())
        for field in ('locked','detached','user_modified'):
            protected=e.edited(lambda d:d['facilities'][fid].update({field:True}))
            with self.assertRaises(ValueError):propose(protected,c,r,'MOVE',facility_id=fid,position=[20,30],surface_triangles=FLAT,upgrade_asset=True)
