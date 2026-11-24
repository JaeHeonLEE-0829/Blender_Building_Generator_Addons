"""Evaluate recovered building plans in private scenes for wire preflight."""
from contextlib import contextmanager
import bpy
from mathutils import Matrix,Euler,Vector
from building_creator.blender.adapters.execution import BlenderExecutionAdapter
from building_creator.blender.adapters.city import source_scene
from building_creator.blender.resource_ownership import ResourceOwner,created,scope
from building_creator.application.services.transaction import BuildingTransaction,TransactionFailure
from building_creator.application.services.building import BuildingService
from building_creator.application.services.diagnostics import Diagnostics


class PreviewUnavailable(ValueError):
    pass


class _ScratchAdapter(BlenderExecutionAdapter):
    def persist_steps(self,blueprint,plan):
        # The preview has no authoritative Text IDs and publishes nothing.
        yield from ()
    def record_committed(self,changes):
        pass


def prepare(blueprints,cancelled=lambda:False):
    """Build the same plans as village publication; no Blender access."""
    diagnostics=Diagnostics(enabled=False)
    service=BuildingService(None,diagnostics)
    return {bid:service.prepare(bp,cancelled=cancelled) for bid,bp in sorted(blueprints.items())}


@contextmanager
def recovered_instances(scene,prepared,placements):
    owner=ResourceOwner();result=[]
    try:
        by_design={}
        for pid,p in sorted(placements.items()):
            did=p['design_id']
            if did not in prepared:raise PreviewUnavailable('복구할 건물 설계가 없습니다: '+pid+' / '+did)
            by_design.setdefault(did,[]).append((pid,p))
        for bid,items in sorted(by_design.items()):
            if source_scene(bid) is not None or any(t.get('bc_building_id')==bid for t in bpy.data.texts):
                raise PreviewUnavailable('기존 건물 원본과 식별자가 겹쳐 사전 실현을 생략합니다: '+bid)
            blueprint,plan,changes=prepared[bid]
            if any(c.component.get('state',{}).get('generation')=='DETACHED' for c in plan.components):
                raise PreviewUnavailable('분리된 건물 부품의 사전 실현은 지원하지 않습니다: '+bid)
            with scope(owner):
                scratch=created('scenes',bpy.data.scenes.new('BC isolated recovery building preview'))
                scratch.frame_set(scene.frame_current,subframe=scene.frame_subframe)
                diagnostics=Diagnostics(enabled=False);adapter=_ScratchAdapter(scratch)
                try:BuildingTransaction(adapter,diagnostics).execute(blueprint,None,plan,changes,diagnostics.operation(bid))
                except TransactionFailure as exc:raise PreviewUnavailable('복구 건물의 사전 실현을 완료하지 못했습니다: '+bid+' / '+str(exc)) from exc
                scratch.view_layers[0].update();graph=scratch.view_layers[0].depsgraph
                for obj in scratch.objects:
                    if (obj.hide_viewport and obj.hide_render) or obj.type=='LIGHT':continue
                    if obj.type!='MESH':raise PreviewUnavailable('복구 건물의 평가 형상을 확인할 수 없습니다: '+bid+' / '+obj.name)
                    evaluated=obj.evaluated_get(graph);mesh=None
                    try:
                        mesh=evaluated.to_mesh(preserve_all_data_layers=False,depsgraph=graph)
                        if mesh is None:raise PreviewUnavailable('복구 건물의 평가 메시가 없습니다: '+bid+' / '+obj.name)
                        mesh.calc_loop_triangles();vertices=[list(v.co) for v in mesh.vertices];faces=[list(t.vertices) for t in mesh.loop_triangles]
                        for pid,p in items:
                            matrix=Matrix.Translation(Vector(p['position']))@Euler((0,0,p['yaw']),'XYZ').to_matrix().to_4x4()@obj.matrix_world
                            result.append({'id':pid+'/'+str(obj.get('bc_component_id')),'label':'건물 '+pid+' / '+str(obj.get('bc_component_id')),'matrix':matrix,'vertices':vertices,'faces':faces})
                    finally:
                        if mesh is not None:evaluated.to_mesh_clear()
        yield result
    finally:
        owned=[v for kind in owner.ids for v in getattr(bpy.data,kind) if owner.owns(kind,v)]
        if owned:bpy.data.batch_remove(owned)
