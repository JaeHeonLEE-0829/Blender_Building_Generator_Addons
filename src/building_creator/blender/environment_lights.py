"""Native environment lights behind the existing Environment adapter boundary."""
from array import array
import bpy
from building_creator.core.frames import point
from building_creator.blender.observation import semantic_values,node_signature


def custom(value):
    if isinstance(value,bpy.types.ID):
        # Observed reference content only; never a persistent identity or binding.
        return [value.bl_rna.identifier,value.name_full,value.library.filepath if value.library else None]
    if hasattr(value,'to_dict'):return custom(value.to_dict())
    if hasattr(value,'to_list'):return custom(value.to_list())
    if isinstance(value,dict):return {k:custom(v) for k,v in value.items()}
    if isinstance(value,(list,tuple)):return [custom(v) for v in value]
    return value


def signature(light):
    return {'settings':semantic_values(light),
            'nodes':node_signature(light.node_tree,{}) if getattr(light,'node_tree',None) else None,
            'animated':bool(light.animation_data),'properties':custom(dict(light.items()))}


def pose(geometry):
    frame=geometry.get('frame',{'origin':[0,0,0],'yaw':0})
    return point(frame,geometry['position']),[0,0,frame['yaw']+geometry['yaw']]


def place(obj,geometry):
    position,rotation=pose(geometry)
    obj.rotation_mode='XYZ';obj.location=position;obj.rotation_euler=rotation;obj.scale=(1,1,1)


def create(geometry,previous=None):
    if previous is not None:
        if not isinstance(previous,bpy.types.Light):raise ValueError('기존 환경 광원의 실제 종류가 다릅니다.')
        data=previous.copy()
    else:data=bpy.data.lights.new('Environment facility light',geometry['light_type'])
    from building_creator.blender.resource_ownership import created
    created('lights',data)
    data['bc_environment_owned']=True
    data.energy=geometry['energy'];data.color=geometry['color'];data.shape='DISK';data.size=geometry['size']
    return data


def verify(obj,geometry):
    position,rotation=pose(geometry)
    f32=lambda values:tuple(array('f',values))
    if (obj.type!='LIGHT' or obj.data.type!=geometry['light_type'] or obj.data.shape!='DISK'
        or obj.data.energy!=f32([geometry['energy']])[0]
        or tuple(obj.data.color)!=f32(geometry['color']) or obj.data.size!=f32([geometry['size']])[0]
        or tuple(obj.location)!=f32(position) or tuple(obj.rotation_euler)!=f32(rotation)
        or tuple(obj.scale)!=(1,1,1) or obj.rotation_mode!='XYZ'):
        raise ValueError('실제 환경 광원의 위치·종류·출력·색·크기가 계획과 다릅니다: '+geometry['facility_id'])
