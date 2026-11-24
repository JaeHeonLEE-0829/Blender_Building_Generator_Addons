from copy import deepcopy
from unittest.mock import patch
import unittest
from building_creator.core.environment import EnvironmentDocument,_validation_receipts
class EnvironmentValidationReceipts(unittest.TestCase):
    def setUp(self):_validation_receipts.clear()
    def test_exact_values_reuse_validation_but_every_returned_document_is_independent(self):
        from test_utility_connections import fixture
        e,_,_=fixture();data=e.to_dict();_validation_receipts.clear();original=EnvironmentDocument._validate;calls=[]
        def checked(obj):calls.append(obj);return original(obj)
        with patch.object(EnvironmentDocument,'_validate',checked):
            a,b=EnvironmentDocument(data),EnvironmentDocument(deepcopy(data));self.assertEqual(1,len(calls))
            self.assertEqual(data,a.to_dict());self.assertEqual(data,b.to_dict());self.assertIsNot(a.data,b.data)
            b.data['extensions']['opaque']={'keep':[8]};b.validate();self.assertEqual(2,len(calls));self.assertEqual(data,a.to_dict())
        bad=deepcopy(data);f=next(iter(bad['facilities'].values()));f['position'][0]+=1000
        with self.assertRaises(ValueError):EnvironmentDocument(bad)
    def test_numeric_types_non_JSON_containers_local_and_unknown_changes_do_not_share_proof(self):
        d=EnvironmentDocument().to_dict();EnvironmentDocument(d);bad=deepcopy(d);bad['revision']=0.0
        with self.assertRaisesRegex(ValueError,'revision'):EnvironmentDocument(bad)
        bad=deepcopy(d);bad['extensions']={'future':float('nan')}
        with self.assertRaises(ValueError):EnvironmentDocument(bad)
        from test_utility_connections import fixture
        from building_creator.core.utility_connections import create
        e,_,ids=fixture();v=create(e.data,*ids);data=e.to_dict();data.update(version='1.20.0',utility_spans={v['span_id']:v});EnvironmentDocument(data)
        bad=deepcopy(data);bad['utility_spans'][v['span_id']]['endpoint_binding']=tuple(v['endpoint_binding'])
        with self.assertRaisesRegex(ValueError,'포트'):EnvironmentDocument(bad)
        self.assertTrue(all(type(k[1]) is str for k in _validation_receipts));self.assertLessEqual(len(_validation_receipts),4)
