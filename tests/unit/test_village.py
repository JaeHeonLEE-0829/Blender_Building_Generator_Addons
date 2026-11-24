from copy import deepcopy
import math
import importlib.util
import unittest
from building_creator.core.city import CityDocument,placement,footprint
from building_creator.core.environment import EnvironmentDocument
from building_creator.core.frames import point,resolve
from building_creator.core.values import new_id,seed_for
from building_creator.profiles.authoring import create_blueprint
from building_creator.generators.environment import hillside,EnvironmentGenerator
from building_creator.application.commands.environment import connect_placement,height_stroke
from building_creator.application.commands.village import group_existing,transform,capture,merge,remove


class VillageTests(unittest.TestCase):
    def setUp(self):
        self.env=hillside(size=64,origin=(13,7,2))
        self.city=CityDocument()
        self.bp=create_blueprint('HOUSE')
        self.pid=new_id('plc');self.gid=next(iter(self.env.data['grounds']))
        p=placement(self.bp.building_id,(13,22,3),placement_id=self.pid)
        def setup(d):
            d['designs'][self.bp.building_id]={'design_id':self.bp.building_id,'name':'House','extensions':{'future':{'keep':123}}}
            d['placements'][self.pid]=p
        self.city=self.city.edited(setup)
        self.env,self.city=connect_placement(self.env,self.city,self.pid,{'width':8,'depth':6},self.gid)

    def group(self):
        return group_existing(self.env,self.city,'Village A',pivot=[11,6,1.3])

    @staticmethod
    def scatter(env):
        result=[]
        for c in EnvironmentGenerator().generate(env).components:
            g=c.payload['geometry']
            if g['kind']!='ENV_SCATTER':continue
            for kind,rows in g['groups'].items():
                for row in rows:
                    p=point(g['frame'],row[:3]) if 'frame' in g else row[:3]
                    result.append((kind,p,row[3],row[4],row[5] if len(row)>5 else seed_for(42,row[0],row[1])%3))
        return sorted(result,key=lambda r:(r[0],round(r[1][0],5),round(r[1][1],5)))

    def test_pending_source_outlines_match_full_merged_geometry_and_do_not_allocate_ids(self):
        from building_creator.blender.environment_preview import import_building_outlines,building_box_lines
        from building_creator.core.city import corners
        e,c,vid=self.group()
        preset=capture(e,c,vid,{self.bp.building_id:self.bp})
        original=deepcopy(preset)
        origin=(125.,-63.,7.25);yaw=math.radians(29.)
        outlines=import_building_outlines(preset,origin,yaw)
        self.assertEqual(preset,original)
        self.assertEqual(set(outlines),{self.pid})
        merged,city,designs,owner=merge(e,c,preset,origin,yaw)
        p,=[p for p in city.data['placements'].values() if p['owner_id']==owner]
        self.assertNotEqual(p['placement_id'],self.pid)
        frame=merged.data['frames'][p['frame_id']]
        shape=footprint(designs[p['design_id']].parameters)
        self.assertEqual(outlines[self.pid],building_box_lines(p,shape,frame))
        world=city.world_placements(merged.data['frames'])[p['placement_id']]
        lower=corners(world,shape)
        self.assertEqual(len(outlines[self.pid]),24)
        for expected,actual in zip(lower,outlines[self.pid][:8:2]):
            self.assertLess(math.dist(expected,actual),1e-8)

    def test_incomplete_or_unsupported_source_never_publishes_a_partial_set(self):
        from building_creator.blender.environment_preview import import_building_outlines
        e,c,vid=self.group()
        preset=capture(e,c,vid,{self.bp.building_id:self.bp})
        def outlines(data):
            return import_building_outlines(data,(0.,0.,0.),0.)
        for key,field,value in [('environment','version','9.9.0'),('city','version','9.9.0')]:
            bad=deepcopy(preset);bad['payload'][key][field]=value
            self.assertEqual(outlines(bad),{})
        for version in ('1.7.0','1.8.0','9.9.0'):
            self.assertEqual(outlines(dict(preset,version=version)),{})
        second=deepcopy(preset['payload']['city']['placements'][self.pid])
        second.update(placement_id=new_id('plc'),owner_id=new_id('vlg'))
        preset['payload']['city']['placements'][second['placement_id']]=second
        self.assertEqual(outlines(preset),{})

    @unittest.skipUnless(importlib.util.find_spec('numpy'),'Blender numerical runtime')
    def test_complete_saved_blockout_matches_fresh_rotated_merged_environment_and_all_boxes(self):
        from building_creator.blender.village_blockout import attach,complete_points,segment_signature,KEY
        from building_creator.blender.environment_preview import lines,building_box_lines,import_building_outlines
        e,c,vid=self.group();preset=capture(e,c,vid,{self.bp.building_id:self.bp})
        raw=(e.dumps(),c.dumps());origin=(215.,-84.,9.);yaw=math.radians(31)
        bundle=attach(preset,e,raw,lambda:False)
        self.assertIn(KEY,bundle)
        self.assertEqual(bundle['payload'],preset['payload'])
        outlines=import_building_outlines(bundle,origin,yaw)
        saved=complete_points(bundle,raw,origin,yaw,outlines)
        self.assertIsNotNone(saved)
        env,city,designs,new_vid=merge(e,c,bundle,origin,yaw)
        fresh=[]
        for part in EnvironmentGenerator().generate(env,blockout=True).components:
            fresh.extend(lines(part.payload['geometry']))
        for placement in city.data['placements'].values():
            if placement['owner_id']==new_vid:
                fresh.extend(building_box_lines(placement,footprint(designs[placement['design_id']].parameters),
                                               env.data['frames'][placement['frame_id']]))
        self.assertEqual(segment_signature(saved),segment_signature(fresh))
        self.assertNotIn(KEY,str(env.data['villages'][new_vid]['extensions']))
        self.assertIsNone(complete_points(bundle,(raw[0],'changed'),origin,yaw,outlines))
        self.assertIsNone(complete_points(preset,raw,origin,yaw,outlines))

    @unittest.skipUnless(importlib.util.find_spec('numpy'),'Blender numerical runtime')
    def test_saved_blockout_keeps_duplicates_and_rejects_corrupt_or_future_derived_records(self):
        from building_creator.blender.village_blockout import attach,complete_points,segment_signature,KEY
        from building_creator.blender.environment_preview import import_building_outlines
        from building_creator.core.values import digest
        e,c,vid=self.group();preset=capture(e,c,vid,{self.bp.building_id:self.bp})
        raw=(e.dumps(),c.dumps());origin=(200,31,5);yaw=.5
        outline=import_building_outlines(preset,origin,yaw)
        bundle=attach(preset,e,raw,lambda:False)
        self.assertIn(KEY,bundle)
        broken=deepcopy(bundle);r=broken[KEY];r['incoming']['data']='AQID'
        r['sha256']=digest({k:v for k,v in r.items() if k!='sha256'})
        self.assertIsNone(complete_points(broken,raw,origin,yaw,outline))
        future=dict(preset);future[KEY]={'version':42,'future_fields':['keep']}
        self.assertIs(attach(future,e,raw,lambda:False),future)
        self.assertIsNone(complete_points(future,raw,origin,yaw,outline))
        self.assertNotIn(KEY,attach(preset,e,raw,lambda:True))
        a=(1.,0.,0.);b=(0.,1.,0.);c=(0.,0.,1.)
        self.assertEqual(segment_signature([a,b,b,c,a,b]),segment_signature([c,b,b,a,a,b]))
        self.assertNotEqual(segment_signature([a,b,b,c,a,b]),segment_signature([a,b,b,c]))

    def test_opening_legacy_is_lossless(self):
        self.assertEqual(self.env.dumps(),EnvironmentDocument.loads(self.env.dumps()).dumps())
        self.assertEqual(self.city.dumps(),CityDocument.loads(self.city.dumps()).dumps())
        self.assertEqual('1.0.0',self.env.data['version'])
        self.assertEqual('1.1.0',self.city.data['version'])

    def test_grouping_preserves_original_world_points_and_variants(self):
        before=self.scatter(self.env);e,c,vid=self.group();after=self.scatter(e)
        self.assertEqual(len(before),len(after))
        for a,b in zip(before,after):
            self.assertEqual(a[0],b[0]);self.assertEqual(a[2:],b[2:])
            self.assertLess(math.dist(a[1],b[1]),.001)
        self.assertEqual(self.city.data['placements'][self.pid]['position'],c.world_placements(e.data['frames'])[self.pid]['position'])
        self.assertEqual(self.env.data['grounds'].keys(),e.data['grounds'].keys())
        for bid,design in c.data['designs'].items():
            self.assertEqual(vid,design['owner_id'])
            self.assertEqual(self.city.data['designs'][bid],{k:v for k,v in design.items() if k!='owner_id'})

    def test_missing_frame_and_unsupported_transforms_are_errors(self):
        e,c,vid=self.group()
        from building_creator.application.commands.village import upgrade
        with self.assertRaisesRegex(ValueError,'좌표계'):upgrade(EnvironmentDocument(),c)
        with self.assertRaisesRegex(ValueError,'좌표계'):c.plan()
        with self.assertRaisesRegex(ValueError,'좌표계'):resolve({},'missing')
        d=e.to_dict();fid=d['villages'][vid]['frame_id'];d['frames'][fid]['scale']=2
        with self.assertRaisesRegex(ValueError,'배율'):EnvironmentDocument(d)
        d=e.to_dict();d['grounds'][self.gid]['owner_id']=new_id('vlg')
        with self.assertRaisesRegex(ValueError,'owner'):EnvironmentDocument(d)

    def test_transform_changes_world_only_and_no_tile_regeneration(self):
        e,c,vid=self.group();gen=EnvironmentGenerator();before=gen.generate(e)
        moved=transform(e,vid,[170,80,9],.73);after=gen.generate(moved)
        self.assertEqual(0,gen.metrics['terrain_generated']);self.assertEqual(0,gen.metrics['scatter_generated'])
        self.assertEqual([x.component_id for x in before.components],[x.component_id for x in after.components])
        for a,b in zip(before.components,after.components):
            ag,bg=a.payload['geometry'],b.payload['geometry'];ag.pop('frame');bg.pop('frame')
            self.assertEqual(ag,bg)
        self.assertNotEqual(c.plan(e.data['frames']).input_hash,c.plan(moved.data['frames']).input_hash)
        self.assertEqual(e.data['vegetation'],moved.data['vegetation'])

    def test_seeded_frame_move_reuses_wire_geometry_without_full_payload_decode(self):
        from unittest.mock import patch
        from building_creator.core.contracts.generation import PlannedComponent
        e,c,vid=self.group();before=EnvironmentGenerator().generate(e)
        moved=transform(e,vid,[170,80,9],.73)
        expected=EnvironmentGenerator().generate(moved)
        planner=EnvironmentGenerator()
        with patch.object(PlannedComponent,'payload',property(lambda self: (_ for _ in ()).throw(AssertionError('Full geometry decode')))):
            planner.seed(e,before)
            actual=planner.generate(moved)
        self.assertEqual(expected.hash,actual.hash)
        self.assertEqual([x.payload_json for x in expected.components],[x.payload_json for x in actual.components])
        self.assertEqual(0,planner.metrics['terrain_generated'])
        self.assertEqual(0,planner.metrics['scatter_generated'])
        self.assertEqual(0,planner.metrics['tile_dependency_queries'])

    def test_reopened_unchanged_frames_reuse_exact_immutable_entries(self):
        from building_creator.core.contracts.generation import PlannedComponent,GenerationPlan
        e,c,vid=self.group();before=EnvironmentGenerator().generate(e)
        # Saved plans have no transient provenance or span caches.
        entries=[]
        for old in before.components:
            entry=PlannedComponent(old.component_id,old.payload_json)
            object.__setattr__(entry,'canonical_payload',old.canonical_payload)
            entries.append(entry)
        saved=GenerationPlan(e.building_id,e.hash,tuple(entries))
        planner=EnvironmentGenerator();planner.seed(e,saved)
        after=planner.generate(e)
        self.assertEqual(saved.hash,after.hash)
        self.assertTrue(all(a is b for a,b in zip(saved.components,after.components)))
        self.assertEqual(0,planner.metrics['frame_wrapped'])
        self.assertEqual(len(saved.components),planner.metrics['frame_reused'])


    def test_double_import_forks_designs_preserving_internal_sharing(self):
        e,c,vid=self.group()
        second=deepcopy(c.data['placements'][self.pid]);second['placement_id']=new_id('plc');second.pop('site_id');second['position'][0]+=20
        c=c.edited(lambda d:d['placements'].__setitem__(second['placement_id'],second))
        preset=capture(e,c,vid,{self.bp.building_id:self.bp})
        base=EnvironmentDocument();town=CityDocument()
        a,ac,designs,av=merge(base,town,preset,[0,0,0],.3)
        b,bc,other,bv=merge(a,ac,preset,[180,0,5],-.5)
        self.assertEqual(2,len(b.data['villages']));self.assertEqual(4,len(bc.data['placements']))
        self.assertTrue(set(designs).isdisjoint(other))
        for v in (av,bv):self.assertEqual(1,len({p['design_id'] for p in bc.data['placements'].values() if p['owner_id']==v}))
        original={k:v for k,v in ac.data['placements'].items()}
        self.assertTrue(all(bc.data['placements'][k]==v for k,v in original.items()))
        for gid,settings in a.data['vegetation'].items():self.assertEqual(settings,b.data['vegetation'][gid])

    def test_import_preserves_local_layout_and_does_not_mutate_preset(self):
        e,c,vid=self.group();preset=capture(e,c,vid,{self.bp.building_id:self.bp});saved=deepcopy(preset)
        new,city,designs,v=merge(EnvironmentDocument(),CityDocument(),preset,[170,30,12],1.2)
        self.assertEqual(saved,preset)
        old_points=next(iter(e.data['vegetation'].values()))['frozen_points']
        new_points=next(iter(new.data['vegetation'].values()))['frozen_points']
        self.assertEqual(old_points,new_points)
        self.assertNotEqual({self.bp.building_id},set(designs))
        self.assertEqual(self.bp.to_dict()['extensions'],next(iter(designs.values())).to_dict()['extensions'])

    def test_delete_keeps_ground_and_other_village(self):
        e,c,vid=self.group();preset=capture(e,c,vid,{self.bp.building_id:self.bp})
        both,town,_,other=merge(e,c,preset,[200,0,0])
        deleted,new_city,removed=remove(both,town,other)
        self.assertEqual(e.data['villages'],deleted.data['villages'])
        self.assertEqual(c.data['placements'],new_city.data['placements'])
        self.assertEqual(len(both.data['grounds']),len(deleted.data['grounds']))
        self.assertTrue(removed)
        EnvironmentGenerator().generate(deleted)

    def test_overlap_and_cross_village_connections_block_without_mutation(self):
        e,c,vid=self.group();preset=capture(e,c,vid,{self.bp.building_id:self.bp});before=e.dumps()
        with self.assertRaisesRegex(ValueError,'겹'):merge(e,c,preset,[11,6,1.3])
        linked=e.edited(lambda d:d['connections'].__setitem__('link',{'village_ids':[vid,new_id('vlg')],'locked':True}))
        with self.assertRaisesRegex(ValueError,'연결'):transform(linked,vid,[200,0,0],0)
        with self.assertRaisesRegex(ValueError,'연결'):remove(linked,c,vid)
        self.assertEqual(before,e.dumps())

    def test_local_height_brush_keeps_village_frame(self):
        e,c,vid=self.group();moved=transform(e,vid,[200,0,0],math.pi/2)
        fid=moved.data['villages'][vid]['frame_id'];frame=moved.data['frames'][fid]
        updated=height_stroke(moved,self.gid,point(frame,[0,0]),5,1)
        self.assertLess(math.dist([0,0],updated.data['strokes'][-1]['center']),1e-8)
        self.assertEqual(frame,updated.data['frames'][fid])

    def test_import_preserves_each_villages_expression_and_seed(self):
        e,c,vid=self.group();preset=capture(e,c,vid,{self.bp.building_id:self.bp})
        target=hillside(size=32,origin=(-180,0,0),seed=123,expression='REALISTIC')
        both,town,_,new=merge(target,CityDocument(),preset,[180,0,0])
        plan=EnvironmentGenerator().generate(both)
        imported=[x.payload['geometry'] for x in plan.components if x.component.get('owner_id')==new]
        original=[x.payload['geometry'] for x in plan.components if x.component.get('owner_id')==target.building_id]
        self.assertEqual({'ANIME'},{g['expression'] for g in imported})
        self.assertEqual({'REALISTIC'},{g['expression'] for g in original})
        self.assertEqual(42,both.data['villages'][new]['seed'])

    def test_local_edit_evaluates_only_points_in_affected_tiles(self):
        e,c,vid=self.group();generator=EnvironmentGenerator();before=generator.generate(e)
        total=sum(len(rows) for settings in e.data['vegetation'].values() for rows in settings['frozen_points'].values())
        frame=e.data['frames'][e.data['villages'][vid]['frame_id']]
        edited=height_stroke(e,self.gid,point(frame,[0,0]),3,1)
        generator.generate(edited)
        self.assertGreater(generator.metrics['frozen_points_evaluated'],0)
        self.assertLess(generator.metrics['frozen_points_evaluated'],total/2)
        self.assertLess(generator.metrics['scatter_generated'],5)
        self.assertEqual(0,generator.metrics['frozen_index_points_scanned'])

    def test_delete_retains_scene_library_design_even_if_only_village_used_it(self):
        e,c,vid=self.group()
        c=c.edited(lambda d:d['designs'][self.bp.building_id].update(owner_id=e.building_id))
        _,deleted,removed=remove(e,c,vid)
        self.assertFalse(removed)
        self.assertIn(self.bp.building_id,deleted.data['designs'])

    def test_unknown_scene_and_preset_payloads_survive_import_export_without_clobber(self):
        e,c,vid=self.group()
        from building_creator.application.commands.village import SOURCE_RECORD
        e=e.edited(lambda d:d['villages'][vid]['extensions'].__setitem__(SOURCE_RECORD,{'future_key':'keep archive extension'}))
        e=e.edited(lambda d:(d['extensions'].__setitem__('future',{'raw':'environment'}),d.__setitem__('future_root',[1,2,3])))
        c=c.edited(lambda d:(d['extensions'].__setitem__('future',{'raw':'city'}),d.__setitem__('future_city',{'raw':42})))
        preset=capture(e,c,vid,{self.bp.building_id:self.bp})
        preset['extensions']={'future_preset':{'raw':'keep'}};preset['future_cover']={'path':'original.png'}
        preset['payload']['future_payload']={'keep':[4,5,6]}
        preset['payload']['blueprints']['future_metadata']={'keep':'opaque'}
        from building_creator.core.values import digest
        preset['sha256']=digest(preset['payload'])
        target=EnvironmentDocument().edited(lambda d:d['extensions'].__setitem__('target','unchanged'))
        imported,town,designs,other=merge(target,CityDocument(),preset,[170,0,0])
        self.assertEqual({'target':'unchanged'},imported.data['extensions'])
        exported=capture(imported,town,other,designs)
        self.assertEqual(preset['extensions'],exported['extensions'])
        self.assertEqual(preset['future_cover'],exported['future_cover'])
        self.assertEqual(e.data['extensions'],exported['payload']['environment']['extensions'])
        self.assertEqual(c.data['extensions'],exported['payload']['city']['extensions'])
        self.assertEqual([1,2,3],exported['payload']['environment']['future_root'])
        self.assertEqual({'raw':42},exported['payload']['city']['future_city'])
        self.assertEqual('keep archive extension',next(iter(exported['payload']['environment']['villages'].values()))['extensions'][SOURCE_RECORD]['future_key'])
        self.assertEqual({'keep':[4,5,6]},exported['payload']['future_payload'])
        self.assertEqual({'keep':'opaque'},exported['payload']['blueprints']['future_metadata'])

    def test_capture_and_delete_include_unplaced_village_owned_designs(self):
        e,c,vid=self.group();extra=create_blueprint('HOUSE')
        c=c.edited(lambda d:d['designs'].__setitem__(extra.building_id,{'design_id':extra.building_id,'name':'Unplaced','owner_id':vid}))
        preset=capture(e,c,vid,{self.bp.building_id:self.bp,extra.building_id:extra})
        self.assertEqual(2,len(preset['payload']['blueprints']))
        imported,town,designs,other=merge(EnvironmentDocument(),CityDocument(),preset,[150,0,0])
        self.assertEqual(2,len(designs));self.assertEqual(1,len(town.data['placements']))
        _,deleted,removed=remove(imported,town,other)
        self.assertEqual(2,len(removed));self.assertFalse(deleted.data['designs'])

    def test_exact_recovery_prepares_original_ids_without_mutation(self):
        from building_creator.application.commands.village_exact_recovery import prepare
        e,c,vid=self.group();preset=capture(e,c,vid,{self.bp.building_id:self.bp})
        empty,town,_=remove(e,c,vid,remove_terrain=True)
        before=(empty.dumps(),town.dumps());proposal=prepare(empty,town,preset)
        self.assertEqual(before,(empty.dumps(),town.dumps()))
        self.assertEqual(vid,proposal['village_id'])
        self.assertEqual(e.data['grounds'],proposal['environment'].data['grounds'])
        self.assertEqual(c.data['placements'],proposal['city'].data['placements'])
        self.assertEqual(self.bp.to_dict(),proposal['blueprints'][self.bp.building_id].to_dict())
        with self.assertRaisesRegex(ValueError,'이미 사용'):prepare(e,c,preset)
        corrupt=deepcopy(preset);corrupt['payload']['city']['revision']+=1
        with self.assertRaisesRegex(ValueError,'해시'):prepare(empty,town,corrupt)
        opaque=deepcopy(preset);opaque['payload']['resource_unknown']={'future':[vid,{'keep':True}]};opaque['extensions']={'future':{'keep':True}};opaque['future_header']={'id':vid};opaque['payload']['blueprints']['opaque_vendor']=['not a blueprint',vid]
        from building_creator.core.values import digest
        opaque['sha256']=digest(opaque['payload'])
        original=deepcopy(opaque);restored=prepare(empty,town,opaque);saved=capture(restored['environment'],restored['city'],vid,restored['blueprints'])
        self.assertEqual(original,opaque);self.assertEqual(opaque['payload']['resource_unknown'],saved['payload']['resource_unknown']);self.assertEqual(opaque['payload']['blueprints']['opaque_vendor'],saved['payload']['blueprints']['opaque_vendor']);self.assertEqual(opaque['extensions'],saved['extensions']);self.assertEqual(opaque['future_header'],saved['future_header']);self.assertEqual(before,(empty.dumps(),town.dumps()))
        from building_creator.application.commands.village_textures import export
        self.assertEqual(opaque['payload']['blueprints']['opaque_vendor'],export(saved,{})['payload']['blueprints']['opaque_vendor'])
        from building_creator.application.commands.village import SOURCE_RECORD
        clash=restored['environment'].edited(lambda d:d['villages'][vid]['extensions'][SOURCE_RECORD]['blueprints_extras'].__setitem__(self.bp.building_id,{'opaque':'different'}))
        with self.assertRaisesRegex(ValueError,'충돌'):capture(clash,restored['city'],vid,restored['blueprints'])
        conflict=deepcopy(opaque);conflict['payload']['environment']['villages'][vid]['extensions'][SOURCE_RECORD]={'payload_extras':{'resource_unknown':{'different':True}}};conflict['sha256']=digest(conflict['payload'])
        with self.assertRaisesRegex(ValueError,'충돌'):prepare(empty,town,conflict)
        image=deepcopy(preset);image['payload']['blueprints'][self.bp.building_id]['parameters']['material.texture_color_image']='missing.png';image['sha256']=digest(image['payload'])
        with self.assertRaisesRegex(ValueError,'이미지'):prepare(empty,town,image)


if __name__=='__main__':unittest.main()
