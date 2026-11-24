"""Single component protection uses the existing state, never a second model."""
import unittest
from building_creator.application.commands.editing import set_component_lock
from building_creator.application.services.building import BuildingService
from building_creator.application.services.diagnostics import Diagnostics
from building_creator.profiles.authoring import create_blueprint


class ComponentLockTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bp,_,_=BuildingService(None,Diagnostics()).prepare(create_blueprint('APARTMENT',parameters={'building.style':'SEOUL_LOWRISE','building.floor_count':2,'vegetation.count':0}))
        cls.cid=next(k for k,c in cls.bp.to_dict()['components'].items() if c['semantic']=='OPENING.WINDOW.SLIDING')

    def test_lock_unlock_changes_only_selected_state_and_revision_preserves_future_data(self):
        bp=self.bp.edited(lambda d:d['components'][self.cid]['extensions'].update({'vendor.future':{'items':[1,2,3]}}));raw=bp.dumps();old=bp.to_dict()
        locked=set_component_lock(bp,self.cid,True);expected=bp.to_dict();expected['revision']+=1;expected['components'][self.cid]['state']['lock']='LOCKED'
        self.assertEqual(expected,locked.to_dict());self.assertEqual(raw,bp.dumps());self.assertIs(locked,set_component_lock(locked,self.cid,True))
        out=set_component_lock(locked,self.cid,False);old['revision']+=2;self.assertEqual(old,out.to_dict())

    def test_committed_override_and_seed_lock_are_independent_and_preserved(self):
        def authored(d):
            c=d['components'][self.cid];c['state']['override']='OVERRIDDEN';c['extensions']['org.buildingcreator.authoring']['seed_locked']=True
        bp=self.bp.edited(authored);locked=set_component_lock(bp,self.cid,True);out=set_component_lock(locked,self.cid,False)
        self.assertEqual(bp.component(self.cid),out.component(self.cid))

    def test_detached_locked_override_and_locked_stage_are_never_silently_cleared(self):
        for kind in ('DETACHED','LOCKED_OVERRIDE','STAGE'):
            def protect(d):
                c=d['components'][self.cid]
                if kind=='DETACHED':c['state']['generation']='DETACHED'
                elif kind=='LOCKED_OVERRIDE':c['state']['override']='LOCKED_OVERRIDE'
                else:
                    stage=c['extensions']['org.buildingcreator.authoring']['stage'];next(v for v in d['stage_graph']['nodes'].values() if v['stage_type']==stage)['state']='LOCKED'
            bp=self.bp.edited(protect);raw=bp.dumps()
            for value in (True,False):
                with self.assertRaises(ValueError):set_component_lock(bp,self.cid,value)
                self.assertEqual(raw,bp.dumps())

    def test_missing_identity_and_ambiguous_lock_values_are_explicit_errors(self):
        for cid,value in [('missing',True),(self.cid,1),(self.cid,'LOCKED')]:
            with self.assertRaises(ValueError):set_component_lock(self.bp,cid,value)
