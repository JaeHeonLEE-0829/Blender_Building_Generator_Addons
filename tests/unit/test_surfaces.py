import math
import unittest

from building_creator.generators.surfaces import validate_surface,trim_rows
from building_creator.profiles.authoring import create_blueprint
from building_creator.application.services.building import BuildingService
from building_creator.application.services.diagnostics import Diagnostics


class SurfaceTests(unittest.TestCase):
    def test_invalid_inputs_fail_before_realization(self):
        for key,value in (('material.texture_width',0),('material.texture_height',math.nan),
                          ('material.texture_contrast',2),('material.toon_steps',3.2),
                          ('material.surface_version',3),('material.trim_rows',0),
                          ('material.texture_color_image',[])):
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate_surface({'material.surface_version':2,key:value})
        with self.assertRaises(ValueError):
            validate_surface({'material.surface_version':2,'material.wall_texture':'IMAGE'})
        with self.assertRaises(ValueError):
            validate_surface({'material.surface_version':2,'material.texture_width':.03,'material.texture_grout':.02})

    def test_legacy_documents_keep_legacy_surface_path(self):
        validate_surface({'material.wall_texture':'BRICK'})
        with self.assertRaises(ValueError):
            validate_surface({'material.wall_texture':'WOOD'})
        source=create_blueprint('HOUSE',parameters={'vegetation.count':0})
        def legacy(d):
            d['parameters'].pop('material.surface_version')
            d['extensions']['org.buildingcreator.profiles']['documents'][0]['parameters'].pop('material.surface_version')
        source=source.edited(legacy)
        _,plan,_=BuildingService(None,Diagnostics()).prepare(source)
        self.assertTrue(all('material.surface_version' not in c.payload['geometry']['appearance'] for c in plan.components))

    def test_trim_regions_are_data_and_preserve_role_assignment(self):
        p={'material.surface_version':2,'material.wall_texture':'TRIM','material.texture_color_image':'artist.png'}
        g={'kind':'MESH','materials':['wall','frame','roof','door','metal','paver'],'face_materials':[0,1,2,3,4,5,0]}
        self.assertEqual([0,1,2,3,4,5,0],trim_rows(g,p))
        self.assertIsNone(trim_rows(g,{**p,'material.override_all':True}))
        bp=create_blueprint('HOUSE',parameters={**p,'vegetation.count':0})
        bp,plan,_=BuildingService(None,Diagnostics()).prepare(bp)
        for component in plan.components:
            geometry=component.payload['geometry']
            if geometry['kind']=='MESH':
                self.assertEqual(len(geometry['faces']),len(geometry['surface_trim_rows']))
        again=BuildingService(None,Diagnostics()).prepare(bp)[1]
        self.assertEqual(plan.hash,again.hash)

    def test_surface_settings_change_appearance_without_topology(self):
        bp=create_blueprint('HOUSE',parameters={'vegetation.count':0})
        service=BuildingService(None,Diagnostics())
        bp,first,_=service.prepare(bp)
        changed=bp.edited(lambda d:d['parameters'].update({'material.wall_texture':'BRICK','material.texture_width':.8}))
        _,second,_=service.prepare(changed,first)
        for cid,before in first.by_id.items():
            a=before.payload['geometry']; b=second.by_id[cid].payload['geometry']
            self.assertEqual({k:v for k,v in a.items() if k!='appearance'},
                             {k:v for k,v in b.items() if k!='appearance'})


if __name__=='__main__':
    unittest.main()
