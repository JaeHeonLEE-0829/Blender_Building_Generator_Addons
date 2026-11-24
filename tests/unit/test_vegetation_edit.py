import unittest,math
from copy import deepcopy
from test_parcels import fixture
from building_creator.core.environment import EnvironmentDocument
from building_creator.core.vegetation import KEY,rows,placement_reason,config
from building_creator.core.values import digest
from building_creator.application.commands.vegetation import stroke
from building_creator.generators.environment import EnvironmentGenerator

def fixture_points():
    e,c,r,g,v=fixture();points={'TREE':[[-10,0,0,1.2,.3,2,'old-tree'],[0,0,0,.9,.7,1,'old-middle']],'GRASS':[[10,0,0,.8,1.4,0,'old-grass']]}
    e=e.edited(lambda d:d['vegetation'].__setitem__(g,{'resource_version':4,'seed':42,'ground_id':g,'owner_id':v,'frame_id':d['grounds'][g]['frame_id'],'layout_version':3,'frozen_points':points,'layout_hash':digest(points),'exclusions':[],'future':{'keep':[1,17]}}))
    return e,c,g

class VegetationTests(unittest.TestCase):
    def run_stroke(self,e,c,g,action='ADD',centers=None,**cfg):return stroke(e,c,g,EnvironmentGenerator().generate(e),centers or [[0,15,0]],action,cfg,lambda x,y:0)
    def test_explicit_upgrade_legacy_read_and_unaffected_variation_exact(self):
        e,c,g=fixture_points();raw=e.dumps();p=self.run_stroke(e,c,g);d=p['environment'];self.assertEqual('1.6.0',d.data['version']);self.assertEqual(raw,e.dumps());self.assertEqual(raw,EnvironmentDocument.loads(raw).dumps())
        old=dict((p[6],(k,p)) for k,p in rows(e.data['vegetation'][g]));new=dict((p[6],(k,p)) for k,p in rows(d.data['vegetation'][g]))
        for key,p in old.items():self.assertEqual(p,new[key])
        self.assertEqual({'keep':[1,17]},d.data['vegetation'][g]['future']);self.assertEqual(d.dumps(),EnvironmentDocument.loads(d.dumps()).dumps())
    def test_add_seed_order_and_new_ledger_ids_do_not_change_points(self):
        e,c,g=fixture_points();a=self.run_stroke(e,c,g,centers=[[-5,15,0],[5,15,0]],seed=11);b=self.run_stroke(e,c,g,centers=[[5,15,0],[-5,15,0]],seed=11)
        self.assertEqual(a['environment'].data['vegetation'][g]['frozen_points'],b['environment'].data['vegetation'][g]['frozen_points']);self.assertTrue(a['report']['added'])
        d=self.run_stroke(e,c,g,centers=[[-5,15,0],[5,15,0]],seed=12);self.assertNotEqual(a['report']['added'],d['report']['added'])
    def test_remove_preserves_locked_manual_modified_and_exclusion_history(self):
        e,c,g=fixture_points()
        plan=EnvironmentGenerator().generate(e);p=stroke(e,c,g,plan,[[-10,0,0]],'LOCK',{},lambda x,y:0,entity_id='old-tree');e=p['environment']
        p=stroke(e,c,g,EnvironmentGenerator().generate(e),[[10,0,0]],'EDIT',{'scale':1.4,'yaw':.5,'variant':2},lambda x,y:0,entity_id='old-grass');e=p['environment']
        q=self.run_stroke(e,c,g,'REMOVE',centers=[[0,0,0]],radius=20);s=q['environment'].data['vegetation'][g]
        self.assertEqual(['old-middle'],q['report']['removed']);self.assertEqual({'old-tree','old-grass'},set(q['report']['protected']));self.assertIn('old-middle',s['extensions'][KEY]['removed'])
        a=self.run_stroke(q['environment'],c,g,'ADD',centers=[[0,0,0]],radius=4);self.assertFalse(a['report']['added']);self.assertTrue(a['report']['skipped'])
    def test_replace_retains_point_ids_unknown_tail_scale_yaw_and_variant(self):
        e,c,g=fixture_points()
        p=self.run_stroke(e,c,g,'REPLACE',centers=[[-10,0,0]],kind='ROCK',radius=2);s=p['environment'].data['vegetation'][g]
        self.assertEqual(['old-tree'],p['report']['replaced']);self.assertEqual([-10,0,0,1.2,.3,2,'old-tree'],s['frozen_points']['ROCK'][0]);self.assertEqual(3,len(rows(s)))
    def test_user_edit_lock_and_unknown_metadata_are_retained(self):
        e,c,g=fixture_points();p=stroke(e,c,g,EnvironmentGenerator().generate(e),[[0,0,0]],'EDIT',{'scale':1.5,'yaw':.8,'variant':2},lambda x,y:0,entity_id='old-middle',edit_position=[1,1,0]);e=p['environment'];s=e.data['vegetation'][g]
        self.assertTrue(s['extensions'][KEY]['entities']['old-middle']['user_modified']);q=self.run_stroke(e,c,g,'REPLACE',centers=[[1,1,0]],kind='ROCK',radius=1);self.assertEqual(['old-middle'],q['report']['protected'])
    def test_terrain_and_existing_site_road_authority_not_changed(self):
        e,c,g=fixture_points();p=self.run_stroke(e,c,g)
        for k in ('grounds','regions','roads','sites','parcels','frames'):self.assertEqual(e.data[k],p['environment'].data[k])
        self.assertEqual(c.dumps(),p['city'].dumps())
    def test_height_slope_water_and_exclusions_explicitly_filter(self):
        e,c,g=fixture_points();d=e.data
        self.assertEqual('고도 제외',placement_reason(d,g,[0,0],lambda x,y:10,config({'height_max':1})))
        self.assertEqual('경사 제외',placement_reason(d,g,[0,0],lambda x,y:x*2,config({'slope_max':10})))
        d=deepcopy(d);d['water_edges']['test']={'ground_id':g,'points':[[-10,0,0],[10,0,0]],'width':2}
        self.assertEqual('물가 제외',placement_reason(d,g,[0,0],lambda x,y:0,config({'water_distance':2})))
        self.assertEqual('기존 제외 다각형',placement_reason(e.data,g,[0,0],lambda x,y:0,config({}),exclusions={'exclusions':[[[-2,-2],[2,-2],[2,2],[-2,2]]]}))
    def test_future_ledger_readonly_and_invalid_point_identity_blocks(self):
        e,c,g=fixture_points();e=self.run_stroke(e,c,g)['environment'];d=e.to_dict();d['vegetation'][g]['extensions'][KEY]['version']='99';self.assertTrue(EnvironmentDocument(d).read_only)
        d=e.to_dict();d['vegetation'][g]['frozen_points']['TREE'][1][6]='old-tree';d['vegetation'][g]['layout_hash']=digest(d['vegetation'][g]['frozen_points'])
        with self.assertRaises(ValueError):EnvironmentDocument(d)

    def test_add_and_replace_protection_uses_realized_scale(self):
        from unittest.mock import patch
        e,c,g=fixture_points();seen=[]
        def record(d,g,xy,sample,cfg,**kw):seen.append((xy,cfg['scale']));return None
        with patch('building_creator.application.commands.vegetation.placement_reason',record):
            proposal=self.run_stroke(e,c,g,scale=2,scale_jitter=.7,seed=19)
        created={p[6]:p for _,p in rows(proposal['environment'].data['vegetation'][g]) if p[6] in proposal['report']['added']}
        self.assertTrue(created)
        for point in created.values():self.assertIn((point[:2],point[3]),seen)
        seen.clear()
        with patch('building_creator.application.commands.vegetation.placement_reason',record):
            self.run_stroke(e,c,g,'REPLACE',centers=[[-10,0,0]],kind='TREE',scale=.1,radius=1)
        self.assertEqual([([-10,0],1.2)],seen)

    def test_legacy_five_column_scatter_explicit_edit_retains_visual_variants(self):
        from building_creator.core.vegetation import freeze
        from building_creator.core.values import seed_for
        settings={'seed':17,'exclusions':[],'future':{'keep':[1,2]}}
        groups={'TREE':[[3,4,5,1.3,.7]],'GRASS':[[-2,1,0,.8,-.2]]}
        before=deepcopy(groups);a=freeze(settings,groups);b=freeze(settings,groups)
        self.assertEqual(before,groups);self.assertEqual(a,b)
        for kind,old in groups.items():
            p=a['frozen_points'][kind][0];self.assertEqual(old[0],p[:5]);self.assertEqual(seed_for(42,*p[:2])%3,p[5]);self.assertTrue(p[6])
        self.assertEqual(settings['future'],a['future'])

if __name__=='__main__':unittest.main()
