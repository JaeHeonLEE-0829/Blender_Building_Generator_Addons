"""Disposable scene realization; preview never persists canonical Blueprint texts."""
import bpy
import time
from building_creator.application.services.building import BuildingService
from building_creator.application.services.preview import isolate_plan
from building_creator.blender.adapters.execution import BlenderExecutionAdapter,main_thread


class PreviewAdapter(BlenderExecutionAdapter):
    def persist(self,blueprint,plan):
        for _ in self.persist_steps(blueprint,plan):
            pass

    def persist_steps(self,blueprint,plan):
        # Both synchronous and modal transactions dispatch through this method.
        # Preview identities must never acquire authoritative Text datablocks.
        self.scene['bc_preview_manifest']=plan.hash
        yield 1,1


def create_preview_scene(blueprint,source_scene,source_id):
    main_thread()
    scene=bpy.data.scenes.new('Building Creator Preview')
    scene['bc_preview']=True
    scene['bc_preview_building_id']=blueprint.building_id
    scene['bc_preview_source_id']=source_id
    scene['bc_preview_source_scene']=source_scene.name
    return scene


def link_context_steps(scene,source_scene,time_budget=.012):
    main_thread(); clock=time.monotonic()
    for obj in source_scene.objects:
        if not obj.get('bc_building_id'):
            scene.collection.objects.link(obj)
        if time.monotonic()-clock>=time_budget:
            yield
            clock=time.monotonic()


def clear_preview():
    for _ in clear_preview_steps():
        pass


def clear_preview_steps(*,only=None,exclude=None,time_budget=.012):
    main_thread()
    clock=time.monotonic()
    for scene in list(bpy.data.scenes):
        if scene.get('bc_preview') and scene!=exclude and (only is None or scene==only):
            preview_id=scene.get('bc_preview_building_id')
            for obj in list(scene.objects):
                if preview_id and obj.get('bc_building_id')==preview_id:
                    data=obj.data
                    bpy.data.objects.remove(obj,do_unlink=True)
                    if data and data.get('bc_owned') and data.users==0:
                        if isinstance(data,bpy.types.Mesh):
                            bpy.data.meshes.remove(data)
                        elif isinstance(data,bpy.types.Light):
                            bpy.data.lights.remove(data)
                if time.monotonic()-clock>=time_budget:
                    yield
                    clock=time.monotonic()
            # Clean up only this disposable identity, including legacy preview
            # texts written before persist_steps was overridden.
            for text in list(bpy.data.texts):
                if preview_id and text.get('bc_building_id')==preview_id:
                    bpy.data.texts.remove(text)
            bpy.data.scenes.remove(scene)
            yield


def build_preview(blueprint,diagnostics,assets=None,source_scene=None):
    """Synchronous API for scripts. The interactive operator uses modal steps."""
    main_thread()
    source_scene=source_scene or bpy.context.scene
    from building_creator.application.services.transaction import BuildingTransaction
    from building_creator.blender.adapters.assets import source_snapshots
    from building_creator.blender.adapters.execution import load_plan
    snapshots=source_snapshots(assets) if assets is not None else {}
    compiled,plan,_=BuildingService(None,diagnostics,assets=assets,asset_realizations=snapshots).prepare(
        blueprint,load_plan(blueprint.building_id))
    preview,plan,changes=isolate_plan(compiled,plan)
    scene=create_preview_scene(preview,source_scene,blueprint.building_id)
    try:
        for _ in link_context_steps(scene,source_scene):
            pass
        receipt=BuildingTransaction(PreviewAdapter(scene),diagnostics).execute(
            preview,None,plan,changes,diagnostics.operation(preview.building_id))
        for _ in clear_preview_steps(exclude=scene):
            pass
        return scene,plan,receipt
    except Exception:
        for _ in clear_preview_steps(only=scene):
            pass
        raise
