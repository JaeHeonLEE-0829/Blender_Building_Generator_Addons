"""Read-only semantic overlay; no generation or mutation in draw callbacks."""
import json
import bpy
from mathutils import Vector

_handle=None


def draw():
    context=bpy.context
    if not hasattr(context.scene,'bc_settings') or not context.scene.bc_settings.overlay:
        return
    obj=context.active_object
    if not obj or not obj.get('bc_payload'):
        return
    import gpu
    from gpu_extras.batch import batch_for_shader
    component=json.loads(obj['bc_payload'])['component']
    lines=[]
    def point(position):
        return obj.matrix_world@Vector(position)
    if component['component_type']=='FACADE':
        parameters=component['parameters']
        width=parameters.get('width_m',0); height=parameters.get('height_m',0)
        bays=max(1,int(parameters.get('bay_count',1)))
        for index in range(bays+1):
            u=-width/2+width*index/bays
            lines.extend([point((u,-.12,0)),point((u,-.12,height))])
        payload=json.loads(obj['bc_payload'])
        for rectangle in payload['geometry'].get('evidence',{}).get('opening_rectangles',[]):
            left,low,right,high=rectangle
            corners=[(left,-.12,low),(right,-.12,low),(right,-.12,high),(left,-.12,high)]
            for a,b in zip(corners,corners[1:]+corners[:1]):
                lines.extend([point(a),point(b)])
    for anchor in component['anchors']:
        p=point(anchor['transform']['position'])
        for axis in range(3):
            delta=Vector((.15 if axis==0 else 0,.15 if axis==1 else 0,.15 if axis==2 else 0))
            lines.extend([p-delta,p+delta])
    for port in component['ports']:
        p=point(port['transform']['position'])
        lines.extend([p,p+obj.matrix_world.to_3x3()@Vector(port['direction'])*.5])
    from building_creator.core.semantic.spatial import clearance_bounds
    for clearance in component['clearances']:
        low,high=clearance_bounds(component,clearance)
        corners=[Vector((x,y,z)) for x in (low[0],high[0]) for y in (low[1],high[1]) for z in (low[2],high[2])]
        for i in range(8):
            for bit in (1,2,4):
                if i<(i^bit):
                    lines.extend([corners[i],corners[i^bit]])
    for dependency in component['dependencies']:
        target=next((o for o in context.scene.objects if o.get('bc_component_id')==dependency['target_component_id'] and
                     o.get('bc_building_id')==obj.get('bc_building_id')),None)
        if target:
            lines.extend([obj.matrix_world.translation,target.matrix_world.translation])
    if lines:
        shader=gpu.shader.from_builtin('UNIFORM_COLOR')
        batch=batch_for_shader(shader,'LINES',{'pos':lines})
        shader.bind(); shader.uniform_float('color',(.15,.8,1.,1.)); batch.draw(shader)


def register():
    global _handle
    if not bpy.app.background and _handle is None:
        _handle=bpy.types.SpaceView3D.draw_handler_add(draw,(),'WINDOW','POST_VIEW')


def unregister():
    global _handle
    if _handle is not None:
        bpy.types.SpaceView3D.draw_handler_remove(_handle,'WINDOW'); _handle=None
