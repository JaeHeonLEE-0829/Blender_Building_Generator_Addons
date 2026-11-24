"""Minimal native execution and rollback for curve-bound parcel proposals."""
import unittest
from copy import deepcopy
import bpy
from test_road_frontage import FrontageIntegrationTests
from test_ground_modes import inventory
from building_creator.application.commands.roads import propose as road_edit
from building_creator.blender.adapters.environment import load_environment
from building_creator.blender.adapters.city import load_city
from building_creator.core.roads import identities
from building_creator.core.road_frontage import KEY, CURVED_VERSION, resolve


class CurvedFrontageIntegration(FrontageIntegrationTests):
    def test_curve_preview_cancel_transaction_rollback_and_apply(self):
        self.setup_frontage()
        e,c=load_environment(self.scene),load_city(self.scene)
        rid=self.scene.bc_environment.frontage_road
        region=self.scene.bc_environment.region
        sid=identities(e.data['roads'][rid],rid)[1][0]
        # Fixture preparation only: construct a curved road before recording the
        # scene under test; normal interactive road protection remains unchanged.
        empty=e.edited(lambda d:d['vegetation'].clear())
        p=road_edit(empty,c,rid,region,'CURVE',segment_id=sid,
                    handle_start=[-5,3,0],handle_end=[5,3,0])
        self.assertFalse(p['blocked'],p['report']['reasons'])
        e=e.edited(lambda d:(d.update(version=p['environment'].data['version']),d['roads'].__setitem__(rid,deepcopy(p['environment'].data['roads'][rid]))))
        self.publish({'environment':e,'city':c})
        s=self.scene.bc_environment
        s.frontage_count=1;s.frontage_offset=4;s.frontage_width=8
        s.frontage_depth=5;s.frontage_setback=1;s.frontage_side='RIGHT'
        before=self.state();resources=inventory();physical=self.physical()
        from building_creator.operators.parcels import _drafts
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.parcel_boundary(action='PREVIEW'))
        proposal=_drafts[self.scene.as_pointer()]['proposal']
        self.assertFalse(proposal['blocked'],proposal['report'])
        self.assertEqual(before,self.state());self.assertEqual(resources,inventory())
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.parcel_boundary(action='CANCEL'))
        self.assertEqual(before,self.state());self.assertEqual(resources,inventory())
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.parcel_boundary(action='PREVIEW'))
        proposal=_drafts[self.scene.as_pointer()]['proposal'];pid=proposal['report'][0]['parcel_id']
        def fail(phase):
            if phase=='PRECOMMIT':raise RuntimeError('injected before commit')
        with self.assertRaises(Exception):self.publish(proposal,fault=fail)
        self.assertEqual(before,self.state());self.assertEqual(resources,inventory());self.assertEqual(physical,self.physical())
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.parcel_boundary(action='APPLY'))
        env=load_environment(self.scene);front=env.data['parcels'][pid]['extensions'][KEY]
        self.assertEqual(CURVED_VERSION,front['version']);self.assertEqual(0,resolve(env.data['roads'][rid],front))
        self.assertEqual(physical,self.physical());self.health()
        s.move_mode='RECONNECT';s.move_parcel_id=pid
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.parcel_movement(action='LOAD_CONNECTION'))
        from building_creator.core.curve_frontage import edge_station
        self.assertAlmostEqual(edge_station(env.data['roads'][rid],0,front['side'],front['entry']['road_edge']),s.reconnect_along,places=5)
        s.move_mode='PARCEL';s.move_delta=(0,-.2)
        before=self.state();road_before=deepcopy(env.data['roads'][rid])
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.parcel_movement(action='PREVIEW'))
        from building_creator.operators.parcel_movement import _drafts as movement_drafts
        draft=movement_drafts[self.scene.as_pointer()]
        self.assertFalse(draft['blocked'],draft['report']['reasons']);self.assertEqual(before,self.state())
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.parcel_movement(action='APPLY'))
        moved=load_environment(self.scene);self.assertEqual(road_before,moved.data['roads'][rid])
        self.assertEqual(0,resolve(moved.data['roads'][rid],moved.data['parcels'][pid]['extensions'][KEY]));self.health()

    def test_occupied_curve_reconnect_and_translation(self):
        # Fixture preparation: a full-size private parcel, no reduced house or
        # clearance, and no pre-existing vegetation in this test area.
        from building_creator.generators.environment import hillside
        from building_creator.core.city import CityDocument
        from building_creator.application.commands.village import group_existing
        from building_creator.core.values import new_id
        e=hillside(size=64,road=False);g=next(iter(e.data['grounds']))
        e=e.edited(lambda d:(d['vegetation'].clear(),d['grounds'][g].update(slope=[0,0],amplitude=0)))
        e,c,owner=group_existing(e,CityDocument(),'A',pivot=[0,0,0]);region=next(iter(e.data['regions']));rid=new_id('road')
        e=e.edited(lambda d:d['roads'].__setitem__(rid,{'name':'Existing road','ground_id':g,'owner_id':owner,'frame_id':d['grounds'][g]['frame_id'],'points':[[-28,0,0],[28,0,0]],'width':4,'sidewalk':1,'blend':1}))
        self.import_commit(e,c,{})
        sid=identities(e.data['roads'][rid],rid)[1][0]
        p=road_edit(e,c,rid,region,'CURVE',segment_id=sid,handle_start=[-9,8,0],handle_end=[9,8,0])
        self.assertFalse(p['blocked'],p['report']['reasons']);self.publish(p)
        s=self.scene.bc_environment;s.parcel_operation='FRONTAGE';s.region=region;s.frontage_road=rid;s.frontage_count=1;s.frontage_offset=8;s.frontage_width=18;s.frontage_depth=20;s.frontage_setback=2;s.frontage_side='RIGHT'
        from building_creator.blender.parcel_runtime import proposal
        p=proposal(self.scene);self.assertFalse(p['blocked'],p['report']);self.publish(p);pid=p['report'][0]['parcel_id']
        bp=self.design();env=load_environment(self.scene);poly=env.data['parcels'][pid]['polygon']
        from building_creator.core.parcel_layout import centroid
        center=centroid(poly);s.use_parcel=True;s.parcel_selection_id=pid
        from building_creator.operators.city import shapes
        from building_creator.core.parcels import contains_polygon
        from building_creator.core.city import corners
        shape=shapes(self.scene,load_city(self.scene))[bp.building_id]
        choices=sorted(((x,y) for x in range(-28,29) for y in range(-28,29)),key=lambda p:(p[0]-center[0])**2+(p[1]-center[1])**2)
        chosen=next(((x,y) for x,y in choices if contains_polygon(poly,[list(v[:2]) for v in corners({'position':[x,y,0],'yaw':0,'clearance':0},shape,extra=3)])),None)
        self.assertIsNotNone(chosen,'No placement fits the protected site in the fixture');x,y=chosen
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.city_change(action='PLACE',design_id=bp.building_id,position=(x,y,0),yaw=0),self.scene.bc_city.message)
        env=load_environment(self.scene);city=load_city(self.scene);site_id=next(iter(env.data['sites']));pose=next(iter(city.data['placements']))
        s.move_mode='RECONNECT';s.move_parcel_id=pid
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.parcel_movement(action='LOAD_CONNECTION'));s.reconnect_along+=.2
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.parcel_movement(action='PREVIEW'))
        from building_creator.operators.parcel_movement import _drafts
        self.assertFalse(_drafts[self.scene.as_pointer()]['blocked'],_drafts[self.scene.as_pointer()]['report']['reasons'])
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.parcel_movement(action='APPLY'))
        old=load_environment(self.scene);oldpath=deepcopy(old.data['sites'][site_id]['access']);self.assertTrue(old.data['parcels'][pid]['extensions'][KEY]['entry_target']['external_prefix'])
        s.move_mode='PARCEL';s.move_parcel_id=pid;s.move_delta=(0,-.2);actual_delta=float(s.move_delta[1])
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.parcel_movement(action='PREVIEW'))
        self.assertFalse(_drafts[self.scene.as_pointer()]['blocked'],_drafts[self.scene.as_pointer()]['report']['reasons'])
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.parcel_movement(action='APPLY'))
        moved=load_environment(self.scene);self.assertEqual([[v[0],v[1]+actual_delta,*v[2:]] for v in oldpath[1:]],moved.data['sites'][site_id]['access'][1:])
        self.assertEqual(env.data['roads'],moved.data['roads']);self.assertEqual(site_id,load_city(self.scene).data['placements'][pose]['site_id']);self.health()


if __name__=='__main__':unittest.main()
