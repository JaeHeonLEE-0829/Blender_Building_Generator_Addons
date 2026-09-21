"""Application supplies compatibility context and conservatively transforms clearance."""
import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'src'))
from building_creator.application.services.building import BuildingService
from building_creator.assets import AssetRegistry
from building_creator.core.values import Transform,stable_id
from building_creator.core.semantic.spatial import transform_point
from building_creator.profiles.authoring import create_blueprint
from test_assets_sdk import asset_document


class AssetMetadataIntegrationTests(unittest.TestCase):
    def source(self):
        bp=create_blueprint('HOUSE',parameters={'vegetation.count':0,'building.style':'MODERN',
            'building.region':'KR','building.era':'CONTEMPORARY','material.mode':'PBR'})
        doc=bp.to_dict()
        cid=next(key for key,c in doc['components'].items() if 'WINDOW' in c['semantic'])
        c=doc['components'][cid]
        asset=asset_document('metadata')
        asset['semantic']=c['semantic']
        asset['extensions']['org.buildingcreator.geometry']={'kind':'MESH','vertices':[[0,0,0]],'faces':[],'materials':[],'face_materials':[]}
        asset['compatibility'].update(building_types=['HOUSE'],architectural_styles=['MODERN'],
            regions=['KR'],eras=['CONTEMPORARY'],hosts=[doc['components'][c['host_id']]['semantic']],
            render_styles=['PBR'],size_range={'min':[.01,.01,.01],'max':[10,10,10]})
        return bp,cid,asset

    def resolve(self,bp,cid,asset):
        assets=AssetRegistry(); assets.register(asset)
        bp=bp.edited(lambda d:d['asset_bindings'].update({cid:{'asset_id':asset['asset_id'],
            'asset_version':'1.0.0','binding_mode':'EXACT','content_hash':asset['content_hash']}}))
        return BuildingService(None,None,assets=assets).resolve_assets(bp)[0]

    def test_rich_compatible_context_passes_and_mismatch_fails(self):
        bp,cid,asset=self.source()
        self.assertIn(cid,self.resolve(bp,cid,asset).to_dict()['components'])
        asset['compatibility']['render_styles']=['NPR']
        with self.assertRaisesRegex(ValueError,'render_style'):
            self.resolve(bp,cid,asset)

    def test_rotated_scaled_clearance_encloses_all_transformed_corners(self):
        bp,cid,asset=self.source()
        angle=math.pi/4
        local=Transform((.3,-.4,.5),(math.cos(angle/2),0,0,math.sin(angle/2)),(1,2,1),space='ASSET').to_dict()
        adapter=Transform((1,-2,.4),(math.cos(.2),0,0,math.sin(.2)),(3,.5,2),space='ASSET').to_dict()
        asset['adapter_transform']=adapter
        asset['clearance']=[{'clearance_id':stable_id('clr','metadata'),'purpose':'ACCESS',
            'shape':'BOX','transform':local,'dimensions':[2,1,3]}]
        clearance=self.resolve(bp,cid,asset).to_dict()['components'][cid]['clearances'][0]
        self.assertEqual([1,0,0,0],clearance['transform']['rotation_quaternion'])
        for x in (-1,1):
            for y in (-.5,.5):
                for z in (-1.5,1.5):
                    point=transform_point(transform_point([x,y,z],local),adapter)
                    for axis in range(3):
                        delta=abs(point[axis]-clearance['transform']['position'][axis])
                        self.assertLessEqual(delta,clearance['dimensions'][axis]/2+1e-9)


if __name__=='__main__':
    unittest.main()
