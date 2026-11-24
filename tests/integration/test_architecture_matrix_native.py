"""Current installed use/style/footprint and stepped-massing acceptance.

API native realization, not native UI, F/W/M or a timing benchmark.
"""
from copy import deepcopy
import math,unittest,bpy
from test_architectural_direct_parts_native import ArchitecturalDirectPartsNative
from building_creator.blender import runtime
from building_creator.blender.adapters.execution import load_blueprint,load_plan
from building_creator.application.commands.designs import capture_preset,validate_preset
from building_creator.profiles.authoring import create_blueprint
from building_creator.profiles.architecture import STYLES
from building_creator.core.values import stable_id


class ArchitectureMatrixNative(unittest.TestCase):
    rows=[]

    def check_case(self,profile,style,shape,extra=None):
        fixture=ArchitecturalDirectPartsNative();fixture.setUp()
        try:
            scene=fixture.scene;service=runtime.service(scene)
            parameters={'building.style':style,'building.archetype':shape,**(extra or {})}
            source=create_blueprint(profile,building_id=stable_id('bldg','matrix68',profile,style,shape,extra or {}),seed=41,parameters=parameters)
            source=source.edited(lambda d:d['extensions'].update({'vendor.matrix':{'future':[1,2,3]}}))
            bp,plan,receipt=service.generate(source)
            self.assertEqual('SUCCESS',receipt['outcome']);self.assertEqual([],service.health(bp,plan))
            self.assertEqual(source.extension('vendor.matrix'),bp.extension('vendor.matrix'))
            self.assertEqual(bp.dumps(),load_blueprint(bp.building_id).dumps());self.assertEqual(plan.manifest(),load_plan(bp.building_id).manifest())
            before_raw=bp.dumps();before_plan=plan.manifest()
            again,next_plan,changes=service.prepare(bp,plan)
            self.assertFalse(changes.changes);self.assertEqual(plan.hash,next_plan.hash)
            self.assertEqual(before_raw,bp.dumps());self.assertEqual(before_plan,plan.manifest())
            self.assertEqual(bp.hash,validate_preset(capture_preset(bp,'Matrix native')).hash)
            count=0;vertices=0;faces=0
            for obj in scene.objects:
                if obj.type!='MESH':continue
                count+=1;vertices+=len(obj.data.vertices);faces+=len(obj.data.polygons)
                self.assertTrue(all(math.isfinite(value) for vertex in obj.data.vertices for value in vertex.co))
                # Validate a private copy, never repair the realized result.
                probe=obj.data.copy()
                try:self.assertFalse(probe.validate(verbose=False,clean_customdata=False),obj.get('bc_semantic'))
                finally:bpy.data.meshes.remove(probe)
            for item in plan.components:
                geometry=item.payload['geometry'];points=geometry.get('vertices',[]);seen=set()
                for face in geometry.get('faces',[]):
                    ring=[points[index] for index in face];normal=[0.,0.,0.]
                    for a,b in zip(ring,ring[1:]+ring[:1]):
                        normal[0]+=(a[1]-b[1])*(a[2]+b[2]);normal[1]+=(a[2]-b[2])*(a[0]+b[0]);normal[2]+=(a[0]-b[0])*(a[1]+b[1])
                    self.assertGreater(sum(value*value for value in normal),1e-14,item.component['slot_key'])
                    key=tuple(sorted(tuple(point) for point in ring));self.assertNotIn(key,seen,item.component['slot_key']);seen.add(key)
            self.assertTrue(any(c['semantic']=='OPENING.DOOR.MAIN' for c in bp.to_dict()['components'].values()))
            self.assertGreater(count,0);self.assertGreater(faces,0)
            self.rows.append({'profile':profile,'style':style,'shape':shape,'explicit_parameters':deepcopy(extra or {}),'components':len(plan.components),'real_mesh_objects':count,'vertices':vertices,'faces':faces,'blueprint_hash':bp.hash,'plan_hash':plan.hash,'health':0,'fresh_prepare_no_changes':True,'private_mesh_copy_validation':True,'nonzero_and_no_duplicate_faces_per_component':True,'unknown_and_preset_roundtrip':True})
        finally:fixture.tearDown()

    def test_supported_use_style_R_L_U_and_legacy_T(self):
        for profile in ('APARTMENT','HOUSE','CUSTOM'):
            for style in STYLES:
                for shape in ('RECTANGLE','L','U','T'):
                    with self.subTest(profile=profile,style=style,shape=shape):
                        if (profile,style,shape)==('HOUSE','CIVIC_BRUTALIST','T'):
                            # A compact default T leaves a corner section too
                            # short after the explicit upper setback. Blocking
                            # this input is correct; do not resize it silently.
                            with self.assertRaisesRegex(ValueError,'short wall cannot fit the kit corner sections'):
                                create_blueprint(profile,parameters={'building.style':style,'building.archetype':shape})
                        else:self.check_case(profile,style,shape)

    def test_compact_brutalist_house_T_blocks_and_explicit_larger_T_realizes(self):
        from building_creator.blender.village_runtime import inventory
        before=inventory()
        with self.assertRaisesRegex(ValueError,'short wall cannot fit the kit corner sections'):
            create_blueprint('HOUSE',parameters={'building.style':'CIVIC_BRUTALIST','building.archetype':'T'})
        self.assertEqual(before,inventory())
        self.check_case('HOUSE','CIVIC_BRUTALIST','T',{'site.width':16.,'site.depth':13.,'architecture.wing_width':4.5,'architecture.bar_depth':4.5})

    def test_explicit_lower_wing_and_upper_setback(self):
        for profile in ('APARTMENT','HOUSE','CUSTOM'):
            for style in STYLES:
                with self.subTest(profile=profile,style=style):
                    self.check_case(profile,style,'U',{'site.width':16.,'site.depth':13.,'architecture.wing_width':4.5,'architecture.bar_depth':4.5,'building.floor_count':4,'architecture.wing_drop':1,'architecture.setback_floors':1,'architecture.setback':1.})

    def test_unsupported_occupancy_and_degenerate_envelope_block_before_realization(self):
        for profile in ('FACTORY','TRADITIONAL'):
            for style in STYLES:
                with self.subTest(profile=profile,style=style),self.assertRaisesRegex(ValueError,'residential/mixed use'):
                    create_blueprint(profile,parameters={'building.style':style})
        for values in ({'architecture.wing_width':0.},{'architecture.setback_floors':99},{'building.archetype':'COURTYARD'}):
            with self.subTest(values=values),self.assertRaises(ValueError):create_blueprint(parameters={'building.style':'SEOUL_LOWRISE',**values})
