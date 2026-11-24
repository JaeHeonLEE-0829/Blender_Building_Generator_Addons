import json,math,subprocess,sys,unittest
from pathlib import Path
from building_creator.generators.countryside import countryside,CREATION_RECEIPT
from building_creator.core.vegetation import KEY,freeze
from building_creator.core.values import digest


class CountrysideTreebeltTests(unittest.TestCase):
    def trees(self,e):return next(iter(e.data['vegetation'].values()))['frozen_points']['TREE']

    def test_old_default_is_exact_and_explicit_spacing_is_deterministic(self):
        a=countryside(seed=9);archive=Path(__file__).resolve().parents[2]/'dist/building_creator-0.8.290.zip'
        code='import sys,json;sys.path.insert(0,sys.argv[1]);from building_creator.generators.countryside import countryside;e=countryside(seed=9);print(json.dumps(next(iter(e.data["vegetation"].values()))["frozen_points"]["TREE"]))'
        run=subprocess.run([sys.executable,'-c',code,str(archive)],text=True,encoding='utf8',capture_output=True);self.assertEqual(0,run.returncode,run.stderr);self.assertEqual(self.trees(a),json.loads(run.stdout))
        a,b=countryside(seed=9,tree_spacing=12.),countryside(seed=9,tree_spacing=12.);self.assertNotEqual(a.building_id,b.building_id);self.assertEqual(self.trees(a),self.trees(b));self.assertEqual(12,len(self.trees(a)))
        for x in sorted(set(row[0] for row in self.trees(a))):
            values=sorted(row[1] for row in self.trees(a) if row[0]==x);self.assertTrue(all(abs(q-p-12.)<1e-10 for p,q in zip(values,values[1:])))
        self.assertEqual(12,a.data['extensions'][CREATION_RECEIPT]['tree_count']);self.assertTrue(a.data['extensions'][CREATION_RECEIPT]['draft_only'])

    def test_invalid_spacing_is_rejected_without_shrinking_or_dropping_trees(self):
        for spacing in (True,0.,4.49,24.01,float('inf'),float('nan')):
            with self.assertRaisesRegex(ValueError,'4.5–24'):countryside(tree_spacing=spacing)
        for spacing in (4.5,24.):
            e=countryside(tree_spacing=spacing);self.assertGreaterEqual(len(self.trees(e)),6);self.assertTrue(all(p[3]==.85 for p in self.trees(e)))

    def test_creation_receipt_never_replays_over_frozen_manual_locked_removed_and_unknown_data(self):
        from copy import deepcopy
        from building_creator.generators.environment import EnvironmentGenerator
        e=countryside(tree_spacing=12.);gid=next(iter(e.data['vegetation']));original=e.data['vegetation'][gid]
        def authored(d):
            settings=d['vegetation'][gid];groups=deepcopy(settings['frozen_points']);removed=groups['TREE'].pop();groups['TREE'][0][0]+=.25;key=groups['TREE'][0][6];settings=freeze(settings,groups);meta=settings['extensions'][KEY];meta['entities'][key]={'locked':True,'manual':True,'future':{'keep':1}};meta['removed'][removed[6]]={'kind':'TREE','point':removed};meta['exclusion_discs'].append({'center':removed[:2],'radius':1.});d['vegetation'][gid]=settings
        e=e.edited(authored);before=e.dumps();plan=EnvironmentGenerator(_development_regions=('COUNTRYSIDE',)).generate(e)
        changed=e.edited(lambda d:d['extensions'][CREATION_RECEIPT].update(tree_spacing=6.,future={'opaque':'keep'}));after=EnvironmentGenerator(_development_regions=('COUNTRYSIDE',)).generate(changed)
        self.assertEqual(e.data['vegetation'],changed.data['vegetation']);self.assertEqual({p.component_id:p.hash for p in plan.components},{p.component_id:p.hash for p in after.components});self.assertEqual(before,e.dumps())


if __name__=='__main__':unittest.main()
