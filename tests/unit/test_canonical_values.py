"""Hash optimizations must not alter persistent IDs or archived manifests."""
import json,math,random,unittest
from enum import IntEnum
from building_creator.core.values import canonical_json,normalize

def reference(value):
    if isinstance(value,dict):
        if not all(isinstance(k,str) for k in value):raise ValueError()
        return {k:reference(v) for k,v in sorted(value.items())}
    if isinstance(value,(list,tuple)):return [reference(v) for v in value]
    if isinstance(value,float):
        if not math.isfinite(value):raise ValueError()
        return int(value) if value.is_integer() else value
    if value is None or isinstance(value,(str,int,bool)):return value
    raise TypeError()

class CanonicalValuesTests(unittest.TestCase):
    def test_geometry_metadata_keeps_opaque_root_fields_in_any_canonical_order(self):
        from building_creator.core.contracts.generation import PlannedComponent
        root={'a_future':{'literal':'},"geometry":{}','list':[1,2]},
              'component':{'component_id':'tile','state':{'generation':'GENERATED'}},
              'geometry':{'kind':'ENV_SCATTER','groups':{'TREE':[[1,2,3,1,0]]}},
              'extensions':{'keep':True},'zz_future':[{'opaque':'한글'}]}
        entry=PlannedComponent('tile',json.dumps(root,indent=2))
        changed=entry.with_geometry_fields(root['component'],{'frame':{'origin':[1,2,3],'yaw':.3}})
        expected={**root,'geometry':{**root['geometry'],'frame':{'origin':[1,2,3],'yaw':.3}}}
        self.assertEqual(canonical_json(expected),changed.canonical_payload)
        self.assertEqual('ENV_SCATTER',changed.geometry_value('kind'))
        self.assertEqual(canonical_json(root),changed.with_geometry_fields(root['component'],removed=('frame',)).canonical_payload)

    def test_geometry_metadata_splice_preserves_canonical_bytes_and_unknown_fields(self):
        from building_creator.core.contracts.generation import PlannedComponent
        from unittest.mock import patch
        header={'component_id':'tile','state':{'generation':'GENERATED'},'extensions':{'future':[1,'한글']}}
        geometry={'kind':'ENV_MESH','faces':[[0,1,2]],'vertices':[[1.,0.,-.1]],
                  'extensions':{'literal':',"frame":{"fake":true}','future':[1,{'x':2.5}]},
                  'frame':{'origin':[0,0,0],'yaw':0},'groups':{'TREE':[[1,2,3,1,0]]}}
        original=PlannedComponent.create(header,geometry)
        # Includes the compatibility constructor, where canonicalization is lazy.
        archive=PlannedComponent('tile',json.dumps(original.payload,indent=2))
        for entry in (original,archive):
            _=entry.geometry_fields
            new_header={**header,'owner_id':'village','frame_id':'frame'}
            frame={'origin':[7.,8.,9.],'yaw':.73}
            expected=PlannedComponent.create(new_header,{**geometry,'frame':frame})
            with patch.object(PlannedComponent,'payload',property(lambda self: (_ for _ in ()).throw(AssertionError('Full geometry decode')))):
                moved=entry.with_geometry_fields(new_header,{'frame':frame})
                unframed=moved.with_geometry_fields(header,removed=('frame',))
            self.assertEqual(expected.canonical_payload,moved.canonical_payload)
            self.assertEqual(expected.hash,moved.hash)
            self.assertEqual(PlannedComponent.create(header,{k:v for k,v in geometry.items() if k!='frame'}).hash,unframed.hash)
            self.assertEqual(geometry,original.payload['geometry'])

    def test_cached_plan_headers_and_hashes_preserve_wire_compatibility(self):
        from building_creator.core.contracts.generation import PlannedComponent
        from building_creator.core.values import digest
        component={'component_id':'example','state':{'generation':'GENERATED'},'x':1.}
        entry=PlannedComponent.create(component,{'vertices':[[1.,0.,-.1]]})
        self.assertEqual(digest(entry.payload),entry.hash)
        self.assertEqual(entry.payload['component'],entry.component)
        archive=PlannedComponent(entry.component_id,json.dumps(entry.payload,indent=2))
        self.assertEqual(entry.hash,archive.hash)
        self.assertEqual(entry.component,archive.component)
        header=entry.component;header['state']['generation']='DETACHED'
        self.assertEqual('GENERATED',entry.component['state']['generation'])
    def test_byte_identical_to_archived_canonicalization(self):
        rng=random.Random(19)
        class Number(IntEnum):ONE=1
        class Decimal(float):pass
        values=[None,True,False,Number.ONE,Decimal(2.5),-0.,1e30,1e-30,'한글 🏘']
        for i in range(1000):
            values.append({'z':[rng.random(),rng.uniform(-1e12,1e12),float(i),i],
                           'a':{'rows':((i%3,None),(True,'surface'))}})
        for value in values:
            self.assertEqual(reference(value),normalize(value))
            self.assertEqual(json.dumps(reference(value),ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False),canonical_json(value))
        for value in (float('nan'),float('inf'),-float('inf'),{1:'bad key'}):
            with self.assertRaises(ValueError):canonical_json(value)
        with self.assertRaises(TypeError):canonical_json(object())

    def test_verified_canonical_transport_preserves_unknown_fields_and_rejects_invalid_bytes(self):
        import hashlib
        from building_creator.core.contracts.generation import PlannedComponent
        payload={'0.future':{'opaque':[1,True]},'component':{'component_id':'id','state':{'generation':'GENERATED'}},
                 'geometry':{'rows':[[0,1e-30,1.25]],'future':{'opaque':'한글'}}}
        raw=canonical_json(payload);sha=hashlib.sha256(raw.encode('utf8')).hexdigest()
        entry=PlannedComponent.from_canonical('id',raw,sha)
        self.assertEqual(payload,entry.payload);self.assertEqual(raw,entry.canonical_payload);self.assertEqual(sha,entry.hash)
        for changed in (raw+' ',raw.replace('1.25','1.0'),raw.replace('1.25','NaN'),raw[:-1],raw.replace('"0.future":','"duplicate":0,"duplicate":1,"0.future":')):
            with self.assertRaises(ValueError):PlannedComponent.from_canonical('id',changed,hashlib.sha256(changed.encode('utf8')).hexdigest())
        with self.assertRaises(ValueError):PlannedComponent.from_canonical('other',raw,sha)
        with self.assertRaises(ValueError):PlannedComponent.from_canonical('id',raw,'bad-hash')

if __name__=='__main__':unittest.main()
