"""Scene-owned utility connections follow explicitly grouped existing poles."""
from copy import deepcopy
import unittest
from building_creator.application.commands.village import group_existing
from building_creator.core.frames import point
from building_creator.core.utility_connections import create,layout
from building_creator.core.environment import EnvironmentDocument
from test_utility_connections import fixture
from test_utility_document import document
from test_village_group_facilities import ungroup

def scene_with_wires(kind='POLE_KR'):
    env,city,poles=fixture(kind=kind,stations=(35,41,90))
    env=ungroup(env)
    a=create(env.data,poles[0],poles[1]);b=create(env.data,poles[1],poles[2])
    return document(env,[a,b]),city,poles

class VillageGroupUtility(unittest.TestCase):
    def test_connected_poles_and_all_wire_points_keep_world_positions(self):
        for kind in ('POLE_KR','POLE_JP'):
            with self.subTest(kind=kind):
                env,city,poles=scene_with_wires(kind);raw=env.dumps()
                old={sid:layout(env.data,span) for sid,span in env.data['utility_spans'].items()}
                desired,_,owner=group_existing(env,city,'전선 마을',pivot=[7.25,-3.5,1.25])
                self.assertEqual(raw,env.dumps());self.assertEqual(set(old),set(desired.data['utility_spans']))
                self.assertEqual({owner},{desired.data['facilities'][fid]['owner_id'] for fid in poles})
                for sid,curves in old.items():
                    value=desired.data['utility_spans'][sid]
                    self.assertEqual(env.data['utility_spans'][sid]['channels'],value['channels'])
                    for before,after in zip(curves,layout(desired.data,value)):
                        self.assertEqual(before['wire_id'],after['wire_id'])
                        for a,b in zip(before['points'],after['points']):
                            for x,y in zip(point(before['frame'],a),point(after['frame'],b)):self.assertAlmostEqual(x,y,places=8)
                self.assertEqual(desired.dumps(),EnvironmentDocument.loads(desired.dumps()).dumps())

    def test_protected_and_opaque_connections_block_without_mutation(self):
        env,city,poles=scene_with_wires();sid=next(iter(env.data['utility_spans']))
        for fields in ({'locked':True},{'detached':True},{'user_modified':True},
                       {'attachments':[{'keep':1}]},{'future_extension':{'keep':1}}):
            with self.subTest(fields=fields):
                candidate=env.edited(lambda d:d['utility_spans'][sid].update(deepcopy(fields)));raw=candidate.dumps()
                with self.assertRaisesRegex(ValueError,sid):group_existing(candidate,city,'blocked',pivot=[7,3,1])
                self.assertEqual(raw,candidate.dumps())

if __name__=='__main__':unittest.main()
