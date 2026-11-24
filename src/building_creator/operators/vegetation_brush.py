"""Native cursor brush: a drag is one atomic edit; mouse motion is only a proposal."""
import math
import bpy
from bpy_extras import view3d_utils
from building_creator.blender import vegetation_runtime as vr

_brushes=set()
def cancel_all():
    for brush in tuple(_brushes):brush.cancel(bpy.context)

class BC_OT_vegetation_brush(bpy.types.Operator):
    bl_idname='building_creator.vegetation_brush';bl_label='식생 브러시 시작';bl_description='추가·제거·교체·가까운 식생 선택. 드래그 한 획은 Undo 한 번. Esc 현재 획 취소/종료'
    @classmethod
    def poll(cls,context):return context.area and context.area.type=='VIEW_3D' and context.scene.get('bc_environment_document')
    def invoke(self,context,event):
        from building_creator.operators.jobs import generation_running
        if generation_running() or _brushes:return {'CANCELLED'}
        self.scene=context.scene;self.area=context.area;self.region=next(r for r in self.area.regions if r.type=='WINDOW');self.rv=self.area.spaces.active.region_3d
        try:self.document,self.gid=vr.target(self.scene);vr.validate(self.scene,self.document,self.gid)
        except ValueError as exc:self.report({'WARNING'},str(exc));return {'CANCELLED'}
        self.centers=[];self.point=None;self.proposal=None;self.pending=False;self.alive=True;self.error=''
        self.timer=context.window_manager.event_timer_add(.05,window=context.window);self.handler=bpy.types.SpaceView3D.draw_handler_add(self._draw,(),'WINDOW','POST_VIEW')
        self.area.header_text_set('식생 브러시 · 왼쪽 드래그 확정 · Esc 획 취소/종료 · Ctrl Z 종료 후 장면 Undo · 보호 항목 유지')
        _brushes.add(self);context.window_manager.modal_handler_add(self);return {'RUNNING_MODAL'}
    def hit(self,context,event):
        if self.scene.bc_environment.veg_ground_id!=self.gid:
            self.error='지면 선택이 바뀌었습니다. Esc로 종료한 뒤 선택 지면에서 다시 시작하세요.'
            self.scene.bc_environment.message=self.error
            return None
        xy=(event.mouse_x-self.region.x,event.mouse_y-self.region.y)
        if not(0<=xy[0]<self.region.width and 0<=xy[1]<self.region.height):return None
        if any(r.type=='UI' and r.width>1 and r.x<=event.mouse_x<r.x+r.width for r in self.area.regions):return None
        from mathutils import Vector
        origin=view3d_utils.region_2d_to_origin_3d(self.region,self.rv,xy);direction=view3d_utils.region_2d_to_vector_3d(self.region,self.rv,xy)
        from building_creator.blender.ground_sources import target_objects
        from building_creator.core.parcels import root
        closest=None
        for obj in target_objects(self.scene,self.document,root(self.document.data,self.gid)):
            inverse=obj.matrix_world.inverted();start=inverse@origin;ray=inverse.to_3x3()@direction
            hit,p,n,index=obj.ray_cast(start,ray)
            if hit:
                world=obj.matrix_world@p;distance=(world-origin).dot(direction)
                if distance>=0 and (closest is None or distance<closest[0]):closest=(distance,world)
        return tuple(closest[1]) if closest else None
    def stamp(self):
        if self.point is None:return
        if self.centers and math.dist(self.centers[-1][:2],self.point[:2])<self.scene.bc_environment.veg_radius*.3:return
        self.centers.append(self.point)
        try:self.proposal=vr.proposal(self.scene,self.centers);self.error='';self.scene.bc_environment.message=vr.message(self.proposal['report'])
        except ValueError as exc:self.error=str(exc);self.proposal=None;self.scene.bc_environment.message=self.error
    def modal(self,context,event):
        from building_creator.operators import vegetation
        from building_creator.operators.jobs import generation_running
        from building_creator.ui.preset_browser import captures_event
        if context.scene!=self.scene:self.cancel(context);return {'CANCELLED'}
        if event.type=='TIMER':
            if self.pending and not self.scene.bc_environment.busy:self.pending=False;self.document=vr.target(self.scene)[0]
            return {'PASS_THROUGH'}
        if captures_event(context,event):return {'PASS_THROUGH'}
        if event.type=='ESC' and event.value=='PRESS':
            if self.pending:
                for job in tuple(vegetation._active):job._task.request_cancel()
                return {'RUNNING_MODAL'}
            if self.centers:self.centers=[];self.proposal=None;self.area.tag_redraw();return {'RUNNING_MODAL'}
            self.cancel(context);return {'FINISHED'}
        if event.ctrl and event.type=='Z' and event.value=='PRESS':self.cancel(context);return {'PASS_THROUGH'}
        if self.pending or generation_running():return {'PASS_THROUGH'}
        if event.type=='MOUSEMOVE':
            self.point=self.hit(context,event)
            if self.centers:self.stamp()
            self.area.tag_redraw();return {'RUNNING_MODAL'} if self.centers else {'PASS_THROUGH'}
        if event.type=='LEFTMOUSE' and event.value=='PRESS':
            self.point=self.hit(context,event)
            if self.point is None:return {'PASS_THROUGH'}
            self.document,self.gid=vr.target(self.scene)
            if self.scene.bc_environment.veg_action=='PICK':
                try:vr.pick(self.scene,self.point);self.scene.bc_environment.message='식생 선택 · '+self.scene.bc_environment.veg_selected[-12:]
                except ValueError as exc:self.scene.bc_environment.message=str(exc)
                self.area.tag_redraw();return {'RUNNING_MODAL'}
            self.centers=[];self.stamp();return {'RUNNING_MODAL'}
        if event.type=='LEFTMOUSE' and event.value=='RELEASE' and self.centers:
            p=self.proposal;self.centers=[];self.proposal=None
            if p:
                vegetation._incoming[self.scene.as_pointer()]=p;self.pending=bpy.ops.building_creator.vegetation(action='STROKE')=={'RUNNING_MODAL'}
            self.area.tag_redraw();return {'RUNNING_MODAL'}
        return {'PASS_THROUGH'}
    def _draw(self):
        if not self.alive or bpy.context.area!=self.area or not self.point:return
        import gpu
        from gpu_extras.batch import batch_for_shader
        shader=gpu.shader.from_builtin('UNIFORM_COLOR');radius=self.scene.bc_environment.veg_radius
        loop=[(self.point[0]+radius*math.cos(i*math.tau/64),self.point[1]+radius*math.sin(i*math.tau/64),self.point[2]+.16) for i in range(65)]
        shader.bind();shader.uniform_float('color',(1,.12,.08,1) if self.error else (.15,1,.4,1));batch_for_shader(shader,'LINE_STRIP',{'pos':loop}).draw(shader)
        if self.proposal:
            from building_creator.core.frames import point
            from building_creator.core.vegetation import rows,metadata
            report=self.proposal['report'];keys=set(report['added']+report['removed']+report['replaced']);env=self.proposal['environment']
            settings=env.data['vegetation'].get(self.gid,{})
            values=[(r['kind'],r['point']) for key,r in metadata(settings).get('removed',{}).items() if key in keys] if report['action']=='REMOVE' else rows(settings)
            frame=env.data['frames'][env.data['grounds'][self.gid]['frame_id']];lines=[]
            for kind,p in values:
                if p[6] not in keys:continue
                x,y,z=point(frame,p[:3]);lines.extend([(x-.2,y,z+.2),(x+.2,y,z+.2),(x,y-.2,z+.2),(x,y+.2,z+.2)])
            shader.uniform_float('color',(1,.2,.1,1) if report['action']=='REMOVE' else (.15,1,.45,1))
            if lines:batch_for_shader(shader,'LINES',{'pos':lines}).draw(shader)
    def cancel(self,context):
        if not self.alive:return
        self.alive=False;self.centers=[];self.proposal=None;_brushes.discard(self);context.window_manager.event_timer_remove(self.timer);bpy.types.SpaceView3D.draw_handler_remove(self.handler,'WINDOW');self.area.header_text_set(None);self.area.tag_redraw()

CLASSES=(BC_OT_vegetation_brush,)
