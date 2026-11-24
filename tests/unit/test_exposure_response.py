from copy import deepcopy
import unittest

from building_creator.core.compositing import EXPOSURE_VERSION, uses_exposure_response, validate
from building_creator.core.scene_look import SceneLookDocument
from building_creator.core.values import new_id
from building_creator.generators.compositing import compile_graph
from test_compositing import ready


def settings(ev=1.):
    config = ready()
    config["composition_version"] = EXPOSURE_VERSION
    config["background"]["color"]["ev"] = ev
    config["capture"] = dict(version=1, mode="FIXED_FRAME", source_set_id=new_id("cset"),
                             engine="BLENDER_EEVEE", layer="ViewLayer", frame=1, subframe=0.)
    config["inputs"]["EXPOSED_FULL"] = dict(config["inputs"]["FULL"], image_id=new_id("cimg"),
                                            layer="ViewLayer", channel="Combined", background_response_ev=ev)
    return config


class ExposureResponseTests(unittest.TestCase):
    def test_corrected_frame_reaches_graph_only_at_the_measured_exposure(self):
        for ev in (1., -.5, 5.25):
            config = settings(ev)
            owner = new_id("look")
            graph = compile_graph(owner, config)
            self.assertTrue(uses_exposure_response(config))
            self.assertIn("EXPOSED_FULL", [i["name"] for i in graph["interface"]])
            inputs = next(n['node_id'] for n in graph['nodes'] if n['role'] == 'inputs')
            ports = {p['name']:p['type'] for p in graph['interface']}
            linked = {port for node,port,_,_ in graph['links'] if node == inputs}
            self.assertTrue(linked <= ports.keys())
            self.assertIn('EXPOSED_FULL', linked)
            self.assertEqual('NodeSocketColor', ports['EXPOSED_FULL'])
            self.assertEqual(graph, compile_graph(owner, deepcopy(config)))
            config["global"]["color"]["contrast"] = 4.
            self.assertTrue(uses_exposure_response(config))
            for field, value in (("ev", ev + .125), ("saturation", .4)):
                other = deepcopy(config)
                other["background"]["color"][field] = value
                self.assertFalse(uses_exposure_response(other))
                self.assertNotIn("EXPOSED_FULL", [i["name"] for i in compile_graph(owner, other)["interface"]])

    def test_frame_domain_provenance_and_legacy_unknown_data(self):
        initial = settings()
        for modify in (
            lambda c: c["inputs"].pop("EXPOSED_FULL"),
            lambda c: c["inputs"]["EXPOSED_FULL"].update(channel="Alpha"),
            lambda c: c["inputs"]["EXPOSED_FULL"].update(size=[8, 16]),
            lambda c: c["inputs"]["EXPOSED_FULL"].update(background_response_ev=0),
            lambda c: c["capture"].update(engine="CYCLES"),
            lambda c: c["capture"].update(layer="Another"),
        ):
            changed = deepcopy(initial)
            modify(changed)
            with self.assertRaises(ValueError):
                validate(changed)
        legacy = ready()
        base = SceneLookDocument().composite(legacy, lighting_active=False)
        historical = base.dumps()
        self.assertEqual(historical, SceneLookDocument.loads(historical).dumps())
        self.assertEqual("1.5.0", base.data["compositing"]["composition_version"])
        selected = base.composite(initial, lighting_active=False)
        reopened = SceneLookDocument.loads(selected.dumps())
        self.assertEqual(selected.dumps(), reopened.dumps())
        self.assertEqual(initial["inputs"], reopened.data["compositing"]["inputs"])
        ordinary = reopened.composite(legacy, lighting_active=False)
        self.assertNotIn("EXPOSED_FULL", ordinary.data["compositing"]["inputs"])
        with_extension = deepcopy(initial)
        with_extension["inputs"]["EXPOSED_FULL"]["artist"] = {"frame": "keep"}
        bound = base.composite(with_extension, lighting_active=False)
        with self.assertRaises(ValueError):
            bound.composite(legacy, lighting_active=False)

    def test_old_role_fields_follow_the_source_version_not_the_incoming_key_order(self):
        for reverse in (False, True):
            legacy = ready()
            if reverse:
                legacy = dict(reversed(list(legacy.items())))
            for role in ('EXPOSED_FULL', 'FULL'):
                config = settings()
                config['inputs'][role]['background_response_ev'] = 1.
                source = SceneLookDocument().composite(config, lighting_active=False)
                original = source.dumps()
                if role == 'FULL':
                    with self.assertRaises(ValueError):
                        source.composite(legacy, lighting_active=False)
                else:
                    result = source.composite(legacy, lighting_active=False)
                    self.assertNotIn('EXPOSED_FULL', result.data['compositing']['inputs'])
                self.assertEqual(original, source.dumps())
