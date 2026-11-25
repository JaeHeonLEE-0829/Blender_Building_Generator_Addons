"""Gesture-owned height brush. Mouse motion edits a proposal, never scene meshes."""
import math
import bpy
from bpy_extras import view3d_utils
from building_creator.blender.adapters.environment import load_environment
from building_creator.application.commands.environment import height_strokes
from building_creator.core.environment import road_strips

_brushes=set()

def cancel_all():
    for brush in tuple(_brushes):brush.cancel(bpy.context)


class BC_OT_environment_brush(bpy.types.Operator):
    bl_idname='building_creator.environment_brush'
    bl_label='지형 높이 브러시'
    bl_description='드래그 한 획을 한 번에 적용합니다. Shift로 낮추기, Esc로 현재 획 취소, 다시 Esc로 종료합니다'

    @classmethod
    def poll(cls,context):
        return context.area and context.area.type=='VIEW_3D' and context.scene.get('bc_environment_document')

    def invoke(self,context,event):
        from building_creator.operators.jobs import generation_running
        if generation_running() or _brushes:return {'CANCELLED'}
        self.scene=context.scene;self.area=context.area
        self.region=next(r for r in self.area.regions if r.type=='WINDOW');self.rv=self.area.spaces.active.region_3d
        self.document=load_environment(self.scene)
        from building_creator.blender.property_groups.environment import target_ground
        try:self.gid=target_ground(self.scene,self.document)
        except ValueError as exc:
            self.report({'WARNING'},str(exc));return {'CANCELLED'}
        if not self.gid:
            self.report({'WARNING'},'외부 지면은 편집 가능한 복사본으로 가져온 뒤 수정하세요.');return {'CANCELLED'}
        self.point=None;self.proposal=None;self._stamps=[];self.last=None;self.pending=False;self.alive=True
        self._ray_targets=[]
        self._outline_doc_hash=None;self._outline_lines=[];self._outline_batch=None
        self._refresh_ray_targets()
        self._ensure_outlines()
        self.timer=context.window_manager.event_timer_add(.05,window=context.window)
        self.handler=bpy.types.SpaceView3D.draw_handler_add(self._draw,(),'WINDOW','POST_VIEW')
        self.area.header_text_set('지형 브러시 · 드래그 확정 · Shift 낮추기 · Esc 현재 획 취소 / 다시 Esc 종료 · 노란 영역 높이 보호')
        _brushes.add(self);context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def _refresh_ray_targets(self):
        try:
            from building_creator.blender.ground_sources import target_objects
            from building_creator.core.parcels import root
            self._ray_targets=list(target_objects(self.scene,self.document,root(self.document.data,self.gid)))
        except Exception:
            self._ray_targets=[
                o for o in self.scene.objects
                if o.type=='MESH'
                and o.get('bc_environment_id')==self.document.building_id
                and not any(m.type=='NODES' for m in o.modifiers)
            ]

    def hit(self,context,event):
        xy=(event.mouse_x-self.region.x,event.mouse_y-self.region.y)
        if not (0<=xy[0]<self.region.width and 0<=xy[1]<self.region.height):return None
        if any(r.type=='UI' and r.width>1 and r.x<=event.mouse_x<r.x+r.width for r in self.area.regions):return None
        origin=view3d_utils.region_2d_to_origin_3d(self.region,self.rv,xy)
        direction=view3d_utils.region_2d_to_vector_3d(self.region,self.rv,xy)
        closest=None
        for obj in self._ray_targets:
            try:
                inverse=obj.matrix_world.inverted()
                start=inverse@origin
                ray=inverse.to_3x3()@direction
                ok,p,_n,_idx=obj.ray_cast(start,ray)
            except (ReferenceError,RuntimeError,ValueError):
                continue
            if ok:
                world=obj.matrix_world@p
                distance=(world-origin).dot(direction)
                if distance>=0 and (closest is None or distance<closest[0]):
                    closest=(distance,world)
        if closest is not None:
            return tuple(closest[1])
        ok,point,_normal,_index,obj,_matrix=self.scene.ray_cast(context.evaluated_depsgraph_get(),origin,direction)
        if not ok or obj.get('bc_environment_id')!=self.document.building_id:return None
        return tuple(point)

    def stamp(self,event):
        if self.point is None:return
        settings=self.scene.bc_environment
        if self.last and math.dist(self.point[:2],self.last[:2])<settings.radius*.3:return
        delta=abs(settings.amount)*(-1 if event.shift else 1)
        self._stamps.append((self.point,float(settings.radius),float(delta)))
        self.last=self.point

    def modal(self,context,event):
        from building_creator.operators import environment
        from building_creator.ui.preset_browser import captures_event
        if context.scene!=self.scene:self.cancel(context);return {'CANCELLED'}
        if event.type=='TIMER':
            if self.pending and not self.scene.bc_environment.busy:
                self.pending=False;self.document=load_environment(self.scene)
                self._refresh_ray_targets();self._ensure_outlines()
            return {'PASS_THROUGH'}
        if captures_event(context,event):return {'PASS_THROUGH'}
        if event.type=='ESC' and event.value=='PRESS':
            if self.pending:
                for job in tuple(environment._active):
                    if job._scene==self.scene:job._task.request_cancel()
                return {'RUNNING_MODAL'}
            if self.proposal is not None:
                self.proposal=None;self._stamps=[];self.last=None;self.area.tag_redraw();return {'RUNNING_MODAL'}
            self.cancel(context);return {'FINISHED'}
        if event.ctrl and event.type=='Z' and event.value=='PRESS':
            self.cancel(context);return {'PASS_THROUGH'}
        if self.pending:return {'PASS_THROUGH'}
        if event.type=='MOUSEMOVE':
            self.point=self.hit(context,event)
            if self.proposal is not None:self.stamp(event)
            self.area.tag_redraw();return {'RUNNING_MODAL'} if self.proposal is not None else {'PASS_THROUGH'}
        if event.type=='LEFTMOUSE' and event.value=='PRESS':
            self.point=self.hit(context,event)
            if self.point is None:return {'PASS_THROUGH'}
            self.document=load_environment(self.scene);self._refresh_ray_targets();self._ensure_outlines()
            self.proposal=True;self._stamps=[];self.last=None
            self.stamp(event);self.area.tag_redraw();return {'RUNNING_MODAL'}
        if event.type=='LEFTMOUSE' and event.value=='RELEASE' and self.proposal is not None:
            stamps=list(self._stamps)
            self.proposal=None;self._stamps=[];self.last=None
            if not stamps:
                self.area.tag_redraw();return {'RUNNING_MODAL'}
            try:
                final_doc=height_strokes(self.document,self.gid,stamps)
            except ValueError as exc:
                self.scene.bc_environment.message=str(exc)
                self.report({'WARNING'},str(exc))
                self.area.tag_redraw();return {'RUNNING_MODAL'}
            environment._edits[self.scene.as_pointer()]=(self.document.hash,final_doc)
            result=bpy.ops.building_creator.environment(action='BRUSH')
            self.pending=result=={'RUNNING_MODAL'}
            self.area.tag_redraw();return {'RUNNING_MODAL'}
        return {'PASS_THROUGH'}

    def _ensure_outlines(self):
        doc_hash=self.document.hash
        if self._outline_doc_hash==doc_hash:return
        from building_creator.core.environment import world_geometry
        lines=[]
        world=world_geometry(self.document)
        for site in world['sites'].values():
            polygon=[(*p[:2],site['height']+.08) for p in site['polygon']]
            if site.get('frame_id'):
                z=world['frames'][site['frame_id']]['origin'][2]
                polygon=[(x,y,h+z) for x,y,h in polygon]
            for a,b in zip(polygon,polygon[1:]+polygon[:1]):lines.extend((a,b))
        for road in world['roads'].values():
            for polygon in road_strips(road):
                height=max(p[2] for p in road['points'])+.22
                points=[(*p,height) for p in polygon]
                for a,b in zip(points,points[1:]+points[:1]):lines.extend((a,b))
        self._outline_doc_hash=doc_hash;self._outline_lines=lines;self._outline_batch=None

    def _draw(self):
        if not self.alive or bpy.context.area!=self.area:return
        import gpu
        from gpu_extras.batch import batch_for_shader
        shader=gpu.shader.from_builtin('UNIFORM_COLOR')
        self._ensure_outlines()
        if self._outline_lines and self._outline_batch is None:
            self._outline_batch=batch_for_shader(shader,'LINES',{'pos':self._outline_lines})
        shader.bind();shader.uniform_float('color',(1,.7,.12,1))
        if self._outline_batch is not None:self._outline_batch.draw(shader)
        if self._stamps:
            trail=[(pt[0],pt[1],pt[2]+.18) for pt,_r,_d in self._stamps]
            if len(trail)>=2:
                lowering=self._stamps[-1][2]<0
                shader.uniform_float('color',(1,.52,.2,1) if lowering else (.2,1,.65,1))
                batch_for_shader(shader,'LINE_STRIP',{'pos':trail}).draw(shader)
        if self.point:
            radius=self.scene.bc_environment.radius
            points=[(self.point[0]+radius*math.cos(i*math.tau/64),self.point[1]+radius*math.sin(i*math.tau/64),self.point[2]+.12) for i in range(65)]
            shader.uniform_float('color',(.2,.8,1,1));batch_for_shader(shader,'LINE_STRIP',{'pos':points}).draw(shader)

    def cancel(self,context):
        if not self.alive:return
        self.alive=False;self.proposal=None;self._stamps=[];_brushes.discard(self)
        context.window_manager.event_timer_remove(self.timer)
        bpy.types.SpaceView3D.draw_handler_remove(self.handler,'WINDOW')
        self.area.header_text_set(None);self.area.tag_redraw()

CLASSES=(BC_OT_environment_brush,)
