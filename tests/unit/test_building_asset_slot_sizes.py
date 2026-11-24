"""Bounded exact assets must see the actual architectural slot dimensions."""
from copy import deepcopy
import unittest
from test_assets_sdk import asset_document
from building_creator.assets import AssetRegistry
from building_creator.application.services.building import BuildingService
from building_creator.application.services.diagnostics import Diagnostics
from building_creator.profiles.authoring import create_blueprint
from building_creator.core.values import digest


class BuildingAssetSlotSizeTests(unittest.TestCase):
    def test_existing_declared_dimensions_and_unknown_slots_keep_their_contract(self):
        from building_creator.application.services.asset_dimensions import slot_dimensions
        for parameters,expected in [({'dimensions':[2,3,4]},[2,3,4]),({'width_m':2,'height_m':3},[2,.24,3]),({'width_m':2,'height_m':3,'depth_m':.4},[2,.4,3]),({'kit_kind':'FUTURE_MODULE'},None),({'kit_kind':'BALCONY','width_m':2,'depth_m':.8,'height_m':1.5},[2,.8,1.5])]:
            part={'parameters':parameters};before=deepcopy(part);self.assertEqual(expected,slot_dimensions(part,{}));self.assertEqual(before,part)

    def slot(self,semantic,style):
        bp=create_blueprint('APARTMENT',parameters={'building.style':style,'building.floor_count':2,'vegetation.count':0})
        bp,plan,_=BuildingService(None,Diagnostics()).prepare(bp)
        cid=next(k for k,c in bp.to_dict()['components'].items() if c['semantic']==semantic)
        return bp,plan,cid

    def candidate(self,bp,plan,cid,size):
        c=bp.to_dict()['components'][cid];geometry=deepcopy(plan.by_id[cid].payload['geometry']);asset=asset_document('bounded-'+c['semantic']);asset['semantic']=c['semantic']
        asset['extensions']['org.buildingcreator.geometry']=geometry;asset['content_hash']=digest(geometry);asset['compatibility']['size_range']=size
        registry=AssetRegistry();registry.register(asset)
        edited=bp.edited(lambda d:d['asset_bindings'].update({cid:{'asset_id':asset['asset_id'],'asset_version':asset['version'],'content_hash':asset['content_hash'],'binding_mode':'EXACT'}}))
        return edited,BuildingService(None,Diagnostics(),assets=registry),asset

    def test_balcony_exact_binding_cannot_bypass_size_range_when_height_parameter_is_implicit(self):
        bp,plan,cid=self.slot('EXTERIOR.BALCONY','SEOUL_LOWRISE');self.assertNotIn('height_m',bp.to_dict()['components'][cid]['parameters'])
        edited,svc,_=self.candidate(bp,plan,cid,{'min':[.0001]*3,'max':[100,100,.001]})
        with self.assertRaisesRegex(ValueError,'maximum_size'):svc.prepare(edited,plan)

    def test_bounded_balcony_uses_procedural_envelope_and_preserves_ids_and_unknown_data(self):
        bp,plan,cid=self.slot('EXTERIOR.BALCONY','SEOUL_LOWRISE');points=plan.by_id[cid].payload['geometry']['vertices'];dims=[max(v[i] for v in points)-min(v[i] for v in points) for i in range(3)]
        bp=bp.edited(lambda d:d['components'][cid].setdefault('extensions',{}).update({'vendor.keep':{'future':[1,2,3]}}))
        edited,svc,asset=self.candidate(bp,plan,cid,{'min':[v-.00001 for v in dims],'max':[v+.00001 for v in dims]});raw=edited.dumps();out,new,changes=svc.prepare(edited,plan)
        self.assertEqual(raw,edited.dumps());self.assertEqual(set(plan.by_id),set(new.by_id));self.assertEqual(asset['asset_id'],out.to_dict()['asset_bindings'][cid]['asset_id'])
        self.assertEqual({'future':[1,2,3]},out.to_dict()['components'][cid]['extensions']['vendor.keep'])
        self.assertEqual(plan.by_id[cid].payload['component']['transform'],new.by_id[cid].payload['component']['transform'])
        self.assertEqual(plan.by_id[cid].payload['geometry']['vertices'],new.by_id[cid].payload['geometry']['vertices'])
        self.assertEqual({cid},{c.component_id for c in changes.changes})

    def test_existing_declared_door_window_corner_size_constraints_remain_enforced(self):
        for semantic,style in [('OPENING.DOOR.MAIN','SEOUL_LOWRISE'),('OPENING.WINDOW.SLIDING','SEOUL_LOWRISE'),('FACADE.CORNER','TOKYO_SHOWA')]:
            with self.subTest(semantic=semantic):
                bp,plan,cid=self.slot(semantic,style);edited,svc,_=self.candidate(bp,plan,cid,{'min':[.0001]*3,'max':[.001]*3})
                with self.assertRaisesRegex(ValueError,'maximum_size'):svc.prepare(edited,plan)
