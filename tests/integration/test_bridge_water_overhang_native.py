"""Installed background Blender. The operators are dispatched through bpy.ops."""
from copy import deepcopy
import sys
import unittest

import bpy

from test_bridges import fixture
from test_bridges_native import consume
from building_creator.application.services.diagnostics import Diagnostics
from building_creator.application.services.environment import EnvironmentService
from building_creator.blender.adapters.city import CityAdapter
from building_creator.blender.adapters.environment import EnvironmentAdapter, facts, load_environment, load_environment_plan
from building_creator.blender.bridge_runtime import contacts
from building_creator.blender.road_runtime import raw
from building_creator.blender.resource_ownership import ResourceOwner, scope
from building_creator.blender.village_runtime import inventory
from building_creator.core.bridges import ENVIRONMENT_VERSION, shape
from building_creator.core.city import CityDocument
from building_creator.core.environment import EnvironmentDocument
from building_creator.core.values import digest, new_id
from building_creator.core.water_surface import layout
from building_creator.operators import bridges, environment, water_network
from building_creator.validation.reconciliation import reconcile


class BridgeWaterOverhangNative(unittest.TestCase):
    @staticmethod
    def _ids():
        return {(prop.identifier,value.as_pointer(),value.session_uid):value
                for prop in bpy.data.bl_rna.properties if prop.type=="COLLECTION"
                for value in getattr(bpy.data,prop.identifier) if isinstance(value,bpy.types.ID)}

    @staticmethod
    def _references(ids):
        keys={value:key for key,value in ids.items()}
        users=bpy.data.user_map()
        return {key:{keys[user] for user in users.get(value,()) if user in keys} for key,value in ids.items()}

    def setUp(self):
        args=[*getattr(sys,"orig_argv",()),*sys.argv]
        if sys.platform=="win32" and "--factory-startup" not in args:
            import ctypes
            command_line=ctypes.windll.kernel32.GetCommandLineW
            command_line.restype=ctypes.c_wchar_p
            args.extend(command_line().split())
        self.assertTrue(bpy.app.background and "--factory-startup" in args,
                        "Run this allocation audit in an isolated factory-startup background process")
        self.window=bpy.context.window
        self.original=self.window.scene
        self.before=self._ids()
        self.original_refs=self._references(self.before)
        self.owner=ResourceOwner()
        self.scene=None
        self.addCleanup(self._remove_fixture)
        recording=scope(self.owner)
        recording.__enter__()
        self.addCleanup(recording.__exit__,None,None,None)

    def _remove_fixture(self):
        self.window.scene=self.original
        self.assertEqual(self.window.scene,self.original)
        if self.scene is not None:
            from building_creator.blender import bridge_editor,water_editor
            key=self.scene.as_pointer()
            for name,editor,ops in (("WATER",water_editor,water_network),("BRIDGE",bridge_editor,bridges)):
                editor._loaded.pop(key,None)
                ops._drafts.pop(key,None)
                if environment._previews.get(key,{}).get("owner")==name:ops.clear_preview(self.scene)
        current=self._ids()
        added=current.keys()-self.before.keys()
        # Both a new (pointer, session UID) and a fixture allocation receipt
        # are required. Unrelated or newly orphaned user IDs remain untouched.
        owned={k for k in added if self.owner.owns(k[0],current[k])}
        refs=self._references(current)
        outside={k:refs.get(k,set())-owned for k in owned if refs.get(k,set())-owned}
        self.assertFalse(outside, f"Retained data still uses fixture IDs: {outside}")
        if owned:bpy.data.batch_remove([current[k] for k in owned])
        after=self._ids()
        self.assertEqual(set(after),set(self.before),"Unreceipted or missing IDs after fixture cleanup")
        self.assertEqual(self._references(after),self.original_refs)
        self.assertEqual(self.window.scene,self.original)

    def test_water_and_bridge_edits_at_actual_abutment(self):
        scene=self.scene=bpy.data.scenes.new("Water bank beside bridge abutment")
        self.owner.record("scenes",scene)
        self.window.scene=scene
        data,bridge,crossed=fixture()
        data["version"]=ENVIRONMENT_VERSION
        bridge["channel_clearance"]=.25
        edge=data["water_edges"][crossed]
        scope={k:edge[k] for k in ("ground_id","region_id","owner_id","frame_id","water_version")}
        upstream,downstream,neighbor=new_id("wnod"),new_id("wnod"),new_id("wedge")
        for nid,y,role in ((upstream,-15,"SOURCE"),(downstream,-9,"OUTLET")):
            data["water_nodes"][nid]={**scope,"position":[18.50,y,1.],"role":role,"extensions":{}}
        data["water_edges"][neighbor]={**scope,"kind":"CHANNEL","source_id":upstream,"target_id":downstream,
            "control_points":[],"point_ids":[],"width":.25,"depth":.25,"bank_width":.10,"wet_width":.02,
            "flow_speed":1.,"extensions":{}}
        document=EnvironmentDocument(data)
        adapter=EnvironmentAdapter(scene)
        plan=consume(EnvironmentService(adapter,Diagnostics()).execute_steps(None,document))
        city=CityDocument().edited(lambda d:d.update(version="1.2.0"))
        CityAdapter(scene).persist(city,city.plan(data["frames"]))
        contacts(scene,document,plan)
        user=bpy.data.objects.new("Unmanaged bank survey marker",None)
        self.owner.record("objects",user)
        scene.collection.objects.link(user)
        user["original_survey"]="keep"
        user.location=(24,-17,8)
        bpy.context.view_layer.update()

        spec=shape(bridge)
        deck_id=spec["part_ids"][0]
        support_id=spec["abutments"][0]["part_id"]
        def part(plan_value,attribute,value):
            entry,=[e for e in plan_value.components if e.geometry_value(attribute)==value]
            obj,=[o for o in scene.objects if o.get("bc_environment_component")==entry.component_id]
            self.assertEqual(obj.type,"MESH")
            return obj

        def x_range(obj):
            coords=[(obj.matrix_world@v.co).x for v in obj.data.vertices]
            return min(coords),max(coords)

        deck=part(plan,"bridge_part_id",deck_id)
        support=part(plan,"bridge_part_id",support_id)
        deck_edge=x_range(deck)[1]
        overhang=x_range(support)[1]
        self.assertAlmostEqual(deck_edge,18.,places=4)
        self.assertAlmostEqual(overhang,18.20,places=4)
        bank=x_range(part(plan,"water_identity",neighbor))[0]
        self.assertAlmostEqual(bank,18.255,places=4)

        water_op=bpy.ops.building_creator.water_network_edit
        bridge_op=bpy.ops.building_creator.bridge_edit
        settings=scene.bc_environment
        settings.region=scope["region_id"]
        settings.water_mode="EDGE"
        settings.water_edge_action="EDIT"
        settings.water_edge_id=neighbor
        self.assertEqual(water_op(action="LOAD"),{"FINISHED"})
        settings.water_wet_width=.04
        self.assertEqual(water_op(action="PREVIEW"),{"FINISHED"})
        candidate=water_network._drafts[scene.as_pointer()]["proposal"]
        self.assertFalse(candidate["blocked"],candidate["report"])
        self.assertEqual(water_op(action="APPLY"),{"FINISHED"})
        actual=load_environment(scene)
        plan=load_environment_plan(scene)
        self.assertEqual(actual.dumps(),candidate["environment"].dumps())
        self.assertAlmostEqual(actual.data["water_edges"][neighbor]["wet_width"],.04,places=6)
        bank=x_range(part(plan,"water_identity",neighbor))[0]
        self.assertAlmostEqual(bank,18.235,places=4)
        self.assertLess(overhang,bank)
        self.assertEqual(actual.data["bridges"][bridge["bridge_id"]],bridge)
        self.assertFalse(reconcile(plan,adapter.bindings(actual.building_id)))
        contacts(scene,actual,plan)

        def snapshot():
            realized={o.name_full:(o.as_pointer(),o.data.as_pointer() if o.data else None,digest(facts(o)))
                      for o in adapter.objects(actual.building_id)}
            return raw(scene),inventory(),realized,user.as_pointer(),tuple(user.location),user["original_survey"]

        def reject(operator,editor):
            before=snapshot()
            self.assertEqual(operator(action="PREVIEW"),{"FINISHED"})
            preview=editor._drafts[scene.as_pointer()]["proposal"]
            self.assertTrue(preview["blocked"],preview["report"])
            reason=str(preview["report"]["reasons"])
            for identity in (bridge["bridge_id"],support_id,neighbor):self.assertIn(identity,reason)
            self.assertEqual(preview["environment"].dumps(),actual.dumps())
            self.assertEqual(snapshot(),before)
            self.assertEqual(operator(action="APPLY"),{"CANCELLED"})
            self.assertEqual(operator(action="CANCEL"),{"FINISHED"})
            self.assertNotIn(scene.as_pointer(),editor._drafts)
            self.assertNotIn(scene.as_pointer(),environment._previews)
            self.assertEqual(snapshot(),before)

        # Widen only the adjacent bank. The proposed boundary enters the
        # observed abutment by 4.5 cm, with 15.5 cm of clearance to the deck.
        self.assertEqual(water_op(action="LOAD"),{"FINISHED"})
        settings.water_wet_width=.12
        proposed=actual.to_dict()
        proposed["water_edges"][neighbor]["wet_width"]=settings.water_wet_width
        bank_x=min(p[0] for p in layout(proposed)["water-edge:"+neighbor]["outline"])
        self.assertLess(deck_edge,bank_x)
        self.assertLess(bank_x,overhang)
        reject(water_op,water_network)

        # Edit the bridge instead. Only its enlarged abutment would reach the
        # published bank; the deck still misses the channel.
        settings.bridge_action="EDIT"
        settings.bridge_id=bridge["bridge_id"]
        self.assertEqual(bridge_op(action="LOAD"),{"FINISHED"})
        settings.bridge_width=2.20
        wider=deepcopy(bridge)
        wider["width"]=settings.bridge_width
        updated=shape(wider)
        self.assertLess(max(p[0] for p in updated["footprint"]),bank)
        self.assertGreater(max(p[0] for p in updated["abutments"][0]["polygon"]),bank)
        reject(bridge_op,bridges)
