import unittest
from unittest.mock import patch
from building_creator.profiles.authoring import create_blueprint
from building_creator.application.services.building import BuildingService
from building_creator.application.services.diagnostics import Diagnostics
from building_creator.application.services.appearance import prepare_values
from building_creator.core.values import new_id

class AppearanceRefreshTests(unittest.TestCase):
    def test_reused_blueprint_keeps_public_reads_defensive(self):
        bp,previous,_=self.prepared()
        before=bp.dumps();values={'material.color':[.3,.42,.51,1]}
        target,_,_=prepare_values(bp,previous,values)
        expected=target.dumps();values['material.color'][0]=.99
        for document in (target.to_dict(),bp.to_dict()):
            document['parameters']['material.color']=[0,0,0,1]
            document['components'].clear()
        self.assertEqual(before,bp.dumps());self.assertEqual(expected,target.dumps())
        self.assertEqual(bp.hash,bp.hash)

    def prepared(self,**parameters):
        service=BuildingService(None,Diagnostics())
        bp,plan,_=service.prepare(create_blueprint('HOUSE',parameters={'vegetation.count':2,**parameters}))
        return bp,plan,service

    def test_refresh_matches_full_compilation_without_generating_geometry(self):
        for style in ('LEGACY','TOKYO_SHOWA','SEOUL_LOWRISE','CIVIC_BRUTALIST'):
            bp,previous,service=self.prepared(**{'building.style':style})
            values={'material.color':[.3,.42,.51,1],'material.roughness':.31}
            full,expected,_=service.prepare(bp.edited(lambda d:d['parameters'].update(values)),previous)
            with patch('building_creator.generators.building.BuildingGenerator.generate',side_effect=AssertionError('Geometry regenerated')):
                target,actual,_=prepare_values(bp,previous,values)
            self.assertEqual(expected.components,actual.components,style)
            a,b=full.to_dict(),target.to_dict()
            a['metadata']['modified_at']=b['metadata']['modified_at']
            self.assertEqual(a,b,style)

    def test_locked_and_detached_meshes_stay_identical(self):
        bp,previous,service=self.prepared()
        ids=list(bp.to_dict()['components'])[:2]
        def protect(doc):
            doc['components'][ids[0]]['state']['lock']='LOCKED'
            doc['components'][ids[1]]['state']['generation']='DETACHED'
        bp=bp.edited(protect);bp,previous,_=service.prepare(bp)
        target,actual,_=prepare_values(bp,previous,{'material.color':[.7,.2,.3,1]})
        for cid in ids:self.assertEqual(previous.by_id[cid],actual.by_id[cid])

    def test_geometry_edits_and_future_inputs_fall_back(self):
        bp,previous,_=self.prepared()
        self.assertIsNone(prepare_values(bp,previous,{'site.width':20}))
        self.assertIsNone(prepare_values(bp,previous,{'material.wall_texture':'WOOD'}))
        self.assertIsNone(prepare_values(bp.edited(lambda d:d['parameters'].update({'site.width':20})),previous,{'material.roughness':.3}))
        with patch('building_creator.sdk.runtime_registry.implementations',return_value=[('user',object())]):
            self.assertIsNone(prepare_values(bp,previous,{'material.roughness':.3}))
        for value in (-1,float('nan'),float('inf')):
            with self.assertRaises(ValueError):prepare_values(bp,previous,{'material.roughness':value})

if __name__=='__main__':unittest.main()
