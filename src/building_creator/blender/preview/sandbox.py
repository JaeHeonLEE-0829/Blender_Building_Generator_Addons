"""Disposable scene realization; preview never persists canonical Blueprint texts."""
import bpy
from building_creator.core.blueprint.model import BuildingBlueprint
from building_creator.core.values import new_id
from building_creator.application.services.building import BuildingService
from building_creator.blender.adapters.execution import BlenderExecutionAdapter,main_thread


class PreviewAdapter(BlenderExecutionAdapter):
    def persist(self,blueprint,plan):
        self.scene['bc_preview_manifest']=plan.hash


def clear_preview():
    main_thread()
    for scene in list(bpy.data.scenes):
        if scene.get('bc_preview'):
            preview_id=scene.get('bc_preview_building_id')
            for obj in list(scene.objects):
                if preview_id and obj.get('bc_building_id')==preview_id:
                    bpy.data.objects.remove(obj,do_unlink=True)
            bpy.data.scenes.remove(scene)


def build_preview(blueprint,diagnostics,assets=None,source_scene=None):
    main_thread(); clear_preview()
    source_scene=source_scene or bpy.context.scene
    scene=bpy.data.scenes.new('Building Creator Preview'); scene['bc_preview']=True
    scene['bc_preview_source_id']=blueprint.building_id
    scene['bc_preview_source_scene']=source_scene.name
    # Link unmanaged user objects into the temporary scene so context/reference geometry stays visible.
    # They are shared read-only references here; clear_preview only removes preview-generated objects.
    for obj in source_scene.objects:
        if not obj.get('bc_building_id'):
            try:
                scene.collection.objects.link(obj)
            except RuntimeError:
                pass
    try:
        from building_creator.profiles.authoring import compile_blueprint
        document=compile_blueprint(blueprint).to_dict(); document['building_id']=new_id('bldg')
        # Preserve compiled slot IDs and EXACT asset references in the isolated copy.
        document['parameters']['authoring.mode']='EXACT'
        # A separate building identity also isolates rollback Text lookups.
        preview=BuildingBlueprint(document)
        scene['bc_preview_building_id']=preview.building_id
        from building_creator.blender.adapters.assets import source_snapshots
        snapshots=source_snapshots(assets) if assets is not None else {}
        _,plan,receipt=BuildingService(PreviewAdapter(scene),diagnostics,assets=assets,asset_realizations=snapshots).generate(preview)
        scene['bc_preview_source_id']=blueprint.building_id
        return scene,plan,receipt
    except Exception:
        clear_preview()
        raise
