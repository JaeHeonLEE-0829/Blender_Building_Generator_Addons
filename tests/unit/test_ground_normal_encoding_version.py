"""Versioned exact ground normal storage and forward-compatible reading."""
from copy import deepcopy
from pathlib import Path
import subprocess,sys,unittest
from building_creator.application.commands.ground import copy_surface
from building_creator.application.commands.vegetation_resources import normal_encoding
from building_creator.core.city import CityDocument
from building_creator.core.environment import EnvironmentDocument
from building_creator.core.ground_surface import deformed_mesh
from building_creator.core.values import digest
from building_creator.generators.environment import EnvironmentGenerator
from test_ground_modes import grid

KEY='org.buildingcreator.ground.normal_encoding'

def fixture():
    env,city,gid=copy_surface(EnvironmentDocument(),CityDocument(),grid(),[])
    data=env.to_dict();data['version']='1.31.0';mesh=data['grounds'][gid]['mesh']
    mesh['corner_normals']=[[[0,0,1] for _ in face] for face in mesh['faces']]
    mesh[KEY]=normal_encoding(bytes(sum(len(face) for face in mesh['faces'])*4),sum(len(face) for face in mesh['faces']))
    data['grounds'][gid]['mesh_hash']=digest(mesh)
    return EnvironmentDocument(data),gid

class ExactGroundNormalVersion(unittest.TestCase):
    def test_existing_shared_fences_and_road_network_keep_130_geometry(self):
        from test_shared_fences import fixture as fences,create as fence
        from test_road_network import connected
        env,city,parcels=fences();result=fence(env,city,parcels);self.assertFalse(result['blocked'])
        network,_,_,_,_=connected(True)
        for original in (result['environment'],network):
            old=original.edited(lambda d:d.update(version='1.30.0'))
            new=EnvironmentDocument({**old.to_dict(),'version':'1.31.0'})
            self.assertFalse(new.read_only)
            generator=EnvironmentGenerator()
            self.assertEqual({v.component_id:v.canonical_payload for v in generator.generate(old).components},
                             {v.component_id:v.canonical_payload for v in generator.generate(new).components})

    def test_current_and_previous_reader_preserve_raw_authority(self):
        env,gid=fixture();raw=env.dumps();self.assertFalse(env.read_only)
        self.assertEqual(raw,EnvironmentDocument.loads(raw).dumps())
        entry=next(c for c in EnvironmentGenerator().generate(env).components if c.geometry_value('ground_id')==gid)
        self.assertEqual(env.data['grounds'][gid]['mesh'][KEY],entry.payload['geometry'][KEY])
        old=Path(__file__).resolve().parents[2]/'dist/building_creator-0.8.120.zip'
        code="import sys;sys.path.insert(0,sys.argv[1]);from building_creator.core.environment import EnvironmentDocument;s=sys.stdin.read();d=EnvironmentDocument.loads(s);assert d.read_only and d.dumps()==s;print('previous-reader-preserved')"
        result=subprocess.run([sys.executable,'-c',code,str(old)],input=raw,text=True,encoding='utf8',capture_output=True)
        self.assertEqual(0,result.returncode,result.stderr);self.assertIn('previous-reader-preserved',result.stdout)

    def test_future_encoding_is_read_only_and_corruption_fails(self):
        env,gid=fixture();future=env.to_dict();future['grounds'][gid]['mesh'][KEY]['encoding']='future'
        self.assertTrue(EnvironmentDocument(future).read_only)
        corrupt=env.to_dict();corrupt['grounds'][gid]['mesh'][KEY]['sha256']='0'*64
        corrupt['grounds'][gid]['mesh_hash']=digest(corrupt['grounds'][gid]['mesh'])
        with self.assertRaises(ValueError):EnvironmentDocument(corrupt)
        old=env.to_dict();old['version']='1.30.0';self.assertTrue(EnvironmentDocument(old).read_only)

    def test_deformation_does_not_apply_original_encoded_normals_to_new_geometry(self):
        env,gid=fixture();ground=env.data['grounds'][gid];raw=env.dumps()
        changed=deformed_mesh(ground,[],[],[{'center':[0,0,0],'radius':8,'amount':1}])
        self.assertNotIn(KEY,changed);self.assertNotIn('corner_normals',changed);self.assertEqual(raw,env.dumps())
        self.assertIn(KEY,deformed_mesh(ground,[],[],[]))

if __name__=='__main__':unittest.main()
