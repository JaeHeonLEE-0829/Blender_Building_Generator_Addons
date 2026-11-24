"""Versioned family points must survive the existing village authority path."""
import unittest
from copy import deepcopy
from building_creator.generators.environment import hillside,EnvironmentGenerator
from building_creator.core.vegetation import freeze,KEY,rows
from building_creator.core.vegetation_catalog import FAMILIES,encode
from building_creator.core.values import digest
from building_creator.core.city import CityDocument
from building_creator.core.environment import EnvironmentDocument
from building_creator.application.commands.village import group_existing,capture,merge

def fixture():
    env=hillside(32,road=False);gid=next(iter(env.data['grounds']));groups={}
    for e in EnvironmentGenerator().generate(env).components:
        if e.geometry_value('kind')=='ENV_SCATTER':
            for kind,points in e.geometry_value('groups').items():groups.setdefault(kind,[]).extend(points)
    settings=freeze(env.data['vegetation'][gid],groups);settings.update(resource_version=6,resource_base=4)
    settings['extensions'][KEY]['version']='1.3.0';settings['future_settings']={'keep':[17,31]}
    for kind,p in rows(settings):p[5]=encode(kind,len(FAMILIES[kind])-1,p[5]%3);p.extend([{'future_field':[17,31]},['opaque',3.25]])
    settings['layout_hash']=digest(settings['frozen_points']);env=env.edited(lambda d:d['vegetation'].__setitem__(gid,settings))
    return env,CityDocument(),gid

class VillageVegetationResources(unittest.TestCase):
    def test_group_retains_every_unknown_point_tail_and_original_family_identity(self):
        e,c,g=fixture();raw=e.dumps();before={p[6]:(kind,deepcopy(p[3:])) for kind,p in rows(e.data['vegetation'][g])}
        grouped,city,vid=group_existing(e,c,'Family village',pivot=[0,0,0])
        after={p[6]:(kind,p[3:]) for kind,p in rows(grouped.data['vegetation'][g])}
        self.assertEqual(before,after);self.assertEqual(raw,e.dumps());self.assertEqual(6,grouped.data['vegetation'][g]['resource_version']);self.assertEqual({'keep':[17,31]},grouped.data['vegetation'][g]['future_settings'])

    def test_capture_and_independent_imports_keep_family_variants_tails_and_unknown_metadata(self):
        e,c,g=fixture();grouped,city,vid=group_existing(e,c,'Family village',pivot=[0,0,0]);preset=capture(grouped,city,vid,{})
        a,ac,_,av=merge(EnvironmentDocument(),CityDocument(),preset,[0,0,0]);b,bc,_,bv=merge(a,ac,preset,[100,0,0])
        self.assertNotEqual(av,bv);ga=next(k for k,v in b.data['grounds'].items() if v['owner_id']==av);gb=next(k for k,v in b.data['grounds'].items() if v['owner_id']==bv)
        original=[(kind,p[3:]) for kind,p in rows(e.data['vegetation'][g])]
        self.assertEqual(original,[(kind,p[3:]) for kind,p in rows(b.data['vegetation'][ga])]);self.assertEqual(original,[(kind,p[3:]) for kind,p in rows(b.data['vegetation'][gb])])
        self.assertIsNot(b.data['vegetation'][ga],b.data['vegetation'][gb]);self.assertEqual(6,b.data['vegetation'][ga]['resource_version']);self.assertEqual(6,b.data['vegetation'][gb]['resource_version'])
