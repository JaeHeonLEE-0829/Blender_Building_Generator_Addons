import bpy,math
from bpy.props import EnumProperty,StringProperty,FloatProperty,IntProperty,BoolProperty,FloatVectorProperty

_strings={}
def grounds(s,context):
    from building_creator.blender.display_environment import load_environment
    env=load_environment(s.id_data);items=[('NONE','식생 지면 지정','기존 지면을 명시적으로 선택하세요')]
    if env:
        for gid,g in env.data['grounds'].items():
            if g['kind']=='EXTERNAL':continue
            label=env.data.get('villages',{}).get(g.get('owner_id'),{}).get('name','장면')+' · '+gid[-8:]
            items.append((gid,label,gid))
    return [_strings.setdefault(x,x) for x in items]
def get_ground(s):return next((i for i,x in enumerate(grounds(s,None)) if x[0]==s.veg_ground_id),0)
def set_ground(s,i):s.veg_ground_id=grounds(s,None)[i][0]

def families(s,context):
    from building_creator.core.vegetation_catalog import FAMILIES
    return [_strings.setdefault(x,x) for i,(key,label) in enumerate(FAMILIES[s.veg_kind]) for x in [(str(i),label,key,i)]]

def get_family(s):return s.get('veg_family_index',0)

def set_family(s,i):s['veg_family_index']=i

def kind_changed(s,context):
    from building_creator.core.vegetation_catalog import FAMILIES
    if s.get('veg_family_index',0)>=len(FAMILIES[s.veg_kind]):s['veg_family_index']=0

PROPERTIES={
 'veg_ground_id':StringProperty(),
 'veg_ground':EnumProperty(name='편집할 식생 지면',items=grounds,get=get_ground,set=set_ground),
 'veg_action':EnumProperty(name='브러시 작업',items=[('ADD','추가',''),('REMOVE','제거 · 제외 기록',''),('REPLACE','종류 교체',''),('PICK','가까운 항목 선택','')]),
 'veg_kind':EnumProperty(name='종류',items=[(a,b,'') for a,b in [('TREE','나무'),('SHRUB','수풀'),('GRASS','풀'),('ROCK','암석')]],update=kind_changed),
 'veg_family':EnumProperty(name='형태 · 각 3변형',items=families,get=get_family,set=set_family),
 'veg_filter':EnumProperty(name='대상 종류',items=[(a,b,'') for a,b in [('ALL','모든 종류'),('TREE','나무'),('SHRUB','수풀'),('GRASS','풀'),('ROCK','암석')]]),
 'veg_radius':FloatProperty(name='브러시 반경(m)',default=4,min=.1,max=100),
 'veg_spacing':FloatProperty(name='최소 간격(m)',default=2,min=.25,max=50),
 'veg_density':FloatProperty(name='추가 밀도',default=1,min=0,max=1),
 'veg_scale':FloatProperty(name='크기',default=1,min=.05,max=5),
 'veg_scale_jitter':FloatProperty(name='크기 변동',default=.2,min=0,max=.9),
 'veg_yaw':FloatProperty(name='회전',default=0,subtype='ANGLE'),
 'veg_yaw_jitter':FloatProperty(name='회전 변동',default=math.pi,min=0,max=math.tau,subtype='ANGLE'),
 'veg_variant':IntProperty(name='변형 번호',default=0,min=0,max=2),
 'veg_random_variant':BoolProperty(name='추가 변형 무작위',default=True),
 'veg_keep_variation':BoolProperty(name='선택 형태로 교체 · 크기·회전·변형 유지',default=True),
 'veg_seed':IntProperty(name='식생 시드',default=42),
 'veg_slope_max':FloatProperty(name='최대 경사(도)',default=90,min=0,max=90),
 'veg_height_min':FloatProperty(name='최소 월드 고도(m)',default=-10000,min=-10000,max=10000),
 'veg_height_max':FloatProperty(name='최대 월드 고도(m)',default=10000,min=-10000,max=10000),
 'veg_water_distance':FloatProperty(name='물가 제외 거리(m)',default=0,min=0,max=1000),
 'veg_selected':StringProperty(name='선택 식생 ID'),
 'veg_pick_display':StringProperty(options={'HIDDEN'}),
 'veg_position':FloatVectorProperty(name='선택 항목 월드 위치',size=3),
 'veg_details':BoolProperty(name='배치 조건·변형'),
 'veg_entity_details':BoolProperty(name='선택 식생 잠금·수동 수정'),
}
