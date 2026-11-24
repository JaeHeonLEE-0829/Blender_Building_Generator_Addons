"""Whole-preset transitions retain protected parts' existing owned Asset records."""
from copy import deepcopy
import unittest
from test_assets_sdk import asset_document
from test_village_asset_records import mesh
from building_creator.application.commands import village_assets as resources
from building_creator.application.commands.designs import capture_preset,apply_preset
from building_creator.application.services.building import BuildingService
from building_creator.application.services.diagnostics import Diagnostics
from building_creator.profiles.authoring import create_blueprint


class PresetAssetClosureTests(unittest.TestCase):
    def portable(self,label,record=None,*,rich=False):
        bp=create_blueprint('HOUSE',parameters={'vegetation.count':0});cid=next(k for k,c in bp.to_dict()['components'].items() if 'WINDOW' in c['semantic'])
        if record is None:
            asset=asset_document(label);asset['semantic']=bp.component(cid)['semantic'];geometry=mesh();geometry['vendor']['source_building_id_opaque']=bp.building_id
            if rich:
                from building_creator.core.values import Transform,stable_id
                local=Transform(space='ASSET').to_dict()
                asset['anchors']=[{'anchor_id':stable_id('anc',asset['asset_id'],'origin'),'role':'SOURCE.ORIGIN','transform':local,'tags':['unchanged']}]
                asset['ports']=[{'port_id':stable_id('port',asset['asset_id'],'feed'),'type':'ELECTRICAL','transform':local,'direction':[1,0,0],'required':False,'capacity':{'vendor_opaque_owner_id':bp.building_id}}]
                asset['clearance']=[{'clearance_id':stable_id('clr',asset['asset_id'],'space'),'purpose':'CUSTOM','shape':'BOX','transform':local,'dimensions':[.1,.2,.3]}]
            record=resources.record(asset,geometry)
        else:asset=record['asset']
        binding={'asset_id':asset['asset_id'],'asset_version':asset['version'],'content_hash':asset['content_hash'],'binding_mode':'EXACT'}
        bp=bp.edited(lambda d:d['asset_bindings'].update({cid:binding}));bp=resources.attach(bp,[record],{cid:binding})
        bp,plan,_=BuildingService(None,Diagnostics()).prepare(bp)
        return bp,plan,cid,record

    def test_two_portable_presets_keep_protected_target_and_both_immutable_resource_records(self):
        target,prior,cid,a=self.portable('target-owned-window');incoming,_,_,b=self.portable('incoming-owned-window');preset=capture_preset(incoming,'Incoming portable');before=deepcopy(preset);raw=target.dumps()
        result=apply_preset(target,preset);compiled,plan,_=BuildingService(None,Diagnostics()).prepare(result,prior)
        self.assertEqual(target.component(cid),compiled.component(cid));self.assertEqual(target.to_dict()['asset_bindings'][cid],compiled.to_dict()['asset_bindings'][cid])
        records=compiled.to_dict()['extensions'][resources.KEY]['records'];self.assertIn(a,records);self.assertIn(b,records);self.assertEqual(2,len(records))
        self.assertEqual(raw,target.dumps());self.assertEqual(before,preset);self.assertEqual(set(prior.by_id),set(plan.by_id))

    def test_plain_preset_keeps_existing_portable_protected_source_without_provider_fallback(self):
        target,prior,cid,a=self.portable('target-owned-window');incoming=create_blueprint('HOUSE',parameters={'vegetation.count':0});result=apply_preset(target,capture_preset(incoming,'Plain'))
        compiled,plan,_=BuildingService(None,Diagnostics()).prepare(result,prior)
        self.assertEqual([a],compiled.to_dict()['extensions'][resources.KEY]['records']);self.assertEqual(target.component(cid),compiled.component(cid));self.assertEqual(3,compiled.to_dict()['generator']['generator_api_version'])

    def test_same_immutable_resource_identity_with_different_metadata_blocks_and_keeps_inputs(self):
        from building_creator.core.values import digest
        target,_,_,a=self.portable('shared-owned-window');different=deepcopy(a);different['asset']['display_name']={'en':'Different immutable metadata'};different['document_sha256']=digest(different['asset']);incoming,_,_,_=self.portable('unused',different);preset=capture_preset(incoming,'Conflict');raw=target.dumps();before=deepcopy(preset)
        with self.assertRaises(ValueError):apply_preset(target,preset)
        self.assertEqual(raw,target.dumps());self.assertEqual(before,preset)

    def test_identical_immutable_resource_is_deduplicated_without_rewriting_opaque_fields(self):
        target,prior,cid,a=self.portable('shared-identical-window');incoming,_,_,_=self.portable('unused',deepcopy(a));result=apply_preset(target,capture_preset(incoming,'Same source'));compiled,_,_=BuildingService(None,Diagnostics()).prepare(result,prior)
        self.assertEqual([a],compiled.to_dict()['extensions'][resources.KEY]['records']);self.assertEqual(target.component(cid),compiled.component(cid))

    def test_explicit_asset_local_metadata_ids_and_opaque_capacity_survive_rng_projection(self):
        target,prior,cid,a=self.portable('rich-owned-window',rich=True);incoming,_,_,_=self.portable('unused',deepcopy(a));candidate=apply_preset(target,capture_preset(incoming,'Rich source'));compiled,_,_=BuildingService(None,Diagnostics()).prepare(candidate,prior)
        for field in ('anchors','ports','clearances'):self.assertEqual(target.component(cid)[field],compiled.component(cid)[field],field)
        self.assertEqual([a],compiled.to_dict()['extensions'][resources.KEY]['records'])

    def test_metadata_identity_reuse_requires_exact_unambiguous_descriptor(self):
        from building_creator.application.services.building import _retain_matching_ids
        old=[{'anchor_id':'old','role':'same','value':.001}];near=[{'anchor_id':'new','role':'same','value':.001000001}]
        _retain_matching_ids(old,near,'anchor_id');self.assertEqual('new',near[0]['anchor_id'])
        duplicated=old+[dict(old[0],anchor_id='other')];desired=[dict(old[0],anchor_id='new')];_retain_matching_ids(duplicated,desired,'anchor_id');self.assertEqual('new',desired[0]['anchor_id'])
