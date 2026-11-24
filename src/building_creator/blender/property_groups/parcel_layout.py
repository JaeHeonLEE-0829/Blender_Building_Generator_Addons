import bpy
from bpy.props import BoolProperty,StringProperty,FloatProperty

class BCLayoutTarget(bpy.types.PropertyGroup):
    parcel_id:StringProperty();label:StringProperty();selected:BoolProperty(name='배치 대상',default=False)

class BCLayoutPreset(bpy.types.PropertyGroup):
    key:StringProperty();label:StringProperty();weight:FloatProperty(name='가중치',default=1,min=0,max=1e6)

CLASSES=(BCLayoutTarget,BCLayoutPreset)
