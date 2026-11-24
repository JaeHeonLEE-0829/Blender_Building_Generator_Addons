"""Validate the complete inbound native user graph before retiring design sources."""
import hashlib
import json

import bpy

from building_creator.blender.adapters.execution import load_blueprint, load_plan, text_for
from building_creator.blender.resource_ownership import current_owns


DOCUMENT_ROLES = ("blueprint", "plan", "manifest", "binding_overlay")


def label(value):
    ident = value.get("bc_component_id") or value.get("bc_city_placement_id")
    return f"{value.bl_rna.identifier} {value.name_full}" + (f" [{ident}]" if ident else "")


def property_references(value):
    if isinstance(value, bpy.types.ID):
        yield value
    elif hasattr(value, "items"):
        for _, child in value.items():
            yield from property_references(child)
    elif isinstance(value, (tuple, list)):
        for child in value:
            yield from property_references(child)


def prepare(design_ids, *, owner_scene=None, deleting_roots=(), documents=True, final=False):
    """Return actual IDs only. Call again after the last modal yield before disposal."""
    from building_creator.blender.adapters.city import source_scene, source_collection, load_city

    roots = set(deleting_roots)
    errors = set()
    allowed_users = {}
    retired = set()
    geometry = set()
    for obj in roots:
        if obj.library or obj.use_fake_user or set(obj.users_collection) != {owner_scene.collection}:
            errors.add(f"{label(obj)} collections: {', '.join(label(c) for c in obj.users_collection)}")
        allowed_users[obj] = {owner_scene, owner_scene.collection}
    if roots:
        # A Scene can be both the legitimate collection owner and an unrelated
        # pointer user; user_map coalesces those edges to a single owner ID.
        for owner in (owner_scene, owner_scene.collection):
            for key, value in owner.items():
                for obj in roots.intersection(property_references(value)):
                    errors.add(f"{label(obj)} referenced by {label(owner)}[{key}]")
        for obj in roots.intersection({owner_scene.camera, *(m.camera for m in owner_scene.timeline_markers)}):
            errors.add(f"{label(obj)} referenced by camera or marker of {label(owner_scene)}")
    # Another city can own a surviving placement or an unplaced design.
    retained = set()
    if owner_scene is not None:
        for other in bpy.data.scenes:
            if other != owner_scene and (town := load_city(other)):
                retained.update(town.data["designs"])
    for bid in sorted(set(design_ids) - retained):
        scene = source_scene(bid)
        if scene is None:
            continue
        collection = source_collection(bid)
        if set(scene.collection.children) != {collection} or collection.children or scene.collection.objects:
            errors.add(f"{bid} scene contents: " + ", ".join(label(v) for v in
                       (*scene.collection.objects, *scene.collection.children, *collection.children)))
        if any(w.scene == scene for wm in bpy.data.window_managers for w in wm.windows):
            errors.add(f"{bid} open scene: {label(scene)}")
        plan = load_plan(bid)
        expected = plan.component_index if plan is not None else set()
        if not documents and collection.objects:
            errors.add(f"{bid} rollback source still contains: " + ", ".join(label(obj) for obj in collection.objects))
        if final:
            scene.view_layers[0].update()
        materials = {}
        parts = set(collection.objects)
        internal_users = parts | {collection, scene}
        for obj in parts:
            cid = obj.get("bc_component_id")
            authored = obj.get("bc_building_id") == bid and cid in expected
            if not (authored or current_owns("objects", obj)) or obj.get("bc_locked") or obj.get("bc_detached"):
                errors.add(f"{bid} protected or foreign object: {label(obj)}")
            if final and authored:
                from building_creator.blender.observation import fingerprint
                if obj.get("bc_realized_hash") != fingerprint(obj, materials):
                    errors.add(f"{bid} edited source component: {label(obj)}")
            if obj.library or obj.use_fake_user or set(obj.users_collection) != {collection}:
                errors.add(f"{bid} {label(obj)} collections: " + ", ".join(label(c) for c in obj.users_collection))
            if isinstance(obj.data, (bpy.types.Mesh, bpy.types.Light)) and obj.data.get("bc_owned"):
                geometry.add(obj.data)
            allowed_users[obj] = internal_users
        allowed_users[scene] = set()
        allowed_users[collection] = {scene, scene.collection} | {
            obj for obj in roots if obj.instance_collection == collection
        }
        if (scene.library or scene.use_fake_user or scene.users > int(scene.use_extra_user)
                or collection.library or collection.use_fake_user):
            errors.add(f"{bid} protected scene or collection: {label(scene)}, {label(collection)}")
        retired.update((scene, collection, *parts))
        if documents:
            for role in DOCUMENT_ROLES:
                text = text_for(bid, role)
                if text is not None:
                    if not current_owns("texts", text):
                        try:
                            if role == "blueprint":
                                recognized = load_blueprint(bid).building_id == bid
                            elif role == "manifest":
                                recognized = plan is not None and json.loads(text.as_string()) == plan.manifest()
                            elif role == "binding_overlay":
                                overlay = json.loads(text.as_string())
                                recognized = (isinstance(overlay, dict) and overlay.get("version") == 1
                                              and isinstance(overlay.get("components"), dict))
                            else:
                                recognized = plan is not None
                        except (AttributeError, KeyError, TypeError, ValueError):
                            recognized = False
                        if not recognized:
                            errors.add(f"{bid} unrecognized document: {label(text)}")
                    if text.library:
                        errors.add(f"{bid} linked document: {label(text)}")
                    allowed_users[text] = set()
                    retired.add(text)
    removable_data = set()
    if allowed_users:
        graph = bpy.data.user_map(subset=set(allowed_users) | geometry)
        for target, allowed in allowed_users.items():
            for user in graph.get(target, set()) - allowed:
                errors.add(f"{label(target)} referenced by {label(user)}")
        # Shared meshes and lights survive retirement. Unknown/non-ID users
        # keep the data too. The one batch only receives exclusively owned IDs.
        for data in geometry:
            users = graph.get(data, set())
            if users and users <= retired and data.users == len(users) and not data.use_fake_user and not data.library:
                removable_data.add(data)
    if errors:
        raise ValueError("설계 원본의 외부 사용 또는 보호된 데이터: " + " / ".join(sorted(errors)))
    return retired, removable_data


def identity(receipt):
    return frozenset((value.session_uid, label(value),
                      hashlib.sha256(value.as_string().encode("utf8")).hexdigest()
                      if isinstance(value, bpy.types.Text) else None) for value in receipt[0])


def release(receipt, placements=()):
    ids, geometry = receipt
    retiring = ids | geometry | set(placements)
    if retiring:
        bpy.data.batch_remove(retiring)
