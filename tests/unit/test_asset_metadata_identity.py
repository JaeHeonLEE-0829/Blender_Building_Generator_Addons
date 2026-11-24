"""Asset metadata payload strings are values, not implicit Blueprint references."""
from copy import deepcopy
import unittest
from test_preset_asset_closure import PresetAssetClosureTests
from building_creator.application.commands import village_assets as resources
from building_creator.application.commands.designs import apply_preset,capture_preset
from building_creator.application.services.building import BuildingService
from building_creator.application.services.diagnostics import Diagnostics
from building_creator.core.design_identity import imported
from building_creator.core.values import new_id


class AssetMetadataIdentityTests(unittest.TestCase):
    def test_opaque_capacity_equal_to_incoming_rng_identity_stays_a_value(self):
        fixture=PresetAssetClosureTests();incoming,_,_,_=fixture.portable('Incoming seed namespace')
        _,_,_,record=fixture.portable('Opaque source',rich=True)
        asset=deepcopy(record['asset']);asset['ports'][0]['capacity']['vendor_opaque_owner_id']=incoming.building_id
        record=resources.record(asset,record['realization'])
        target,prior,cid,_=fixture.portable('unused',record)
        candidate=apply_preset(target,capture_preset(incoming,'Incoming'))
        compiled,_,_=BuildingService(None,Diagnostics()).prepare(candidate,prior)
        self.assertEqual(target.component(cid)['ports'],compiled.component(cid)['ports'])
        self.assertEqual(record,compiled.to_dict()['extensions'][resources.KEY]['records'][-1])

    def test_independent_import_changes_local_ids_but_keeps_asset_capacity_exact(self):
        bp,_,cid,record=PresetAssetClosureTests().portable('Original asset values',rich=True)
        copy=imported(bp,new_id('bldg'));slot=bp.component(cid)['slot_key']
        new=next(c for c in copy.to_dict()['components'].values() if c['slot_key']==slot)
        old=bp.component(cid)
        self.assertNotEqual(old['ports'][0]['port_id'],new['ports'][0]['port_id'])
        self.assertEqual(old['ports'][0]['capacity'],new['ports'][0]['capacity'])
        self.assertEqual([record],copy.to_dict()['extensions'][resources.KEY]['records'])

    def test_declared_route_port_references_still_follow_rebased_local_ids(self):
        bp,_,_,_=PresetAssetClosureTests().portable('Declared port references',rich=True)
        old=bp.to_dict();copy=imported(bp,new_id('bldg'));new=copy.to_dict()
        ports={p['port_id'] for c in new['components'].values() for p in c['ports']}
        routes=[c for c in new['components'].values() if c['component_type']=='MEP_ROUTE']
        self.assertTrue(routes)
        old_ports={p['port_id'] for c in old['components'].values() for p in c['ports']}
        self.assertFalse(old_ports&ports)
        references=0
        for route in routes:
            for key in ('source_port','target_port'):
                ref=route['parameters'].get(key)
                if ref is not None:self.assertIn(ref,ports);references+=1
        self.assertGreater(references,0)
