import bpy
from building_creator.application.commands.cultivation import FIELDS

_items=[]
_strings={}


def choices(self,context):
    from building_creator.blender.adapters.environment import load_environment
    scene=context.scene if context else self.id_data
    e=load_environment(scene);values=[('NONE','기존 경작 필지 선택','')]
    if e:values.extend((pid,p.get('name',pid),pid) for pid,p in sorted(e.data.get('parcels',{}).items()))
    _items[:]=[_strings.setdefault(v,v) for v in values];return _items


def selection_get(self):
    return next((i for i,v in enumerate(choices(self,None)) if v[0]==self.cultivation_id),0)


def selection_set(self,index):
    values=choices(self,None)
    if not 0<=index<len(values):raise ValueError('기존 필지를 명시적으로 선택하세요.')
    pid='' if index==0 else values[index][0]
    if pid!=self.cultivation_id:self.cultivation_history=''
    self.cultivation_id=pid


PROPERTIES={'cultivation_selection':bpy.props.EnumProperty(name='경작 필지',items=choices,get=selection_get,set=selection_set),'cultivation_id':bpy.props.StringProperty(default='')}
PROPERTIES['cultivation_operation']=bpy.props.EnumProperty(name='경작 작업',items=[('EDIT','기존 경작 편집','경계·작물·둑·명시 지형 추종'),('TO_GENERAL','일반 필지로 전환','작물·둑만 제거하고 정확한 원본 설정 보관 · 지형·경계 유지'),('CREATE','일반 필지에 새 경작 지정','미점유 필지와 표시된 새 작물·둑·정수 시드'),('RESTORE','보관 경작 설정 복원','명시적으로 선택한 원본 설정 · 보호 대상 충돌 시 차단')],default='EDIT')


def histories(self,context):
    from building_creator.blender.adapters.environment import load_environment
    from building_creator.core.cultivation_use import history,known
    scene=context.scene if context else self.id_data
    e=load_environment(scene);p=e.data.get('parcels',{}).get(self.cultivation_id,{}) if e else {};stored=history(p);values=[('NONE','복원할 보관 설정 선택','')]
    if known(stored):values.extend((k,k[:12]+' · seed '+str(v.get('seed')),k) for k,v in sorted(stored['records'].items()))
    return [_strings.setdefault(v,v) for v in values]


def history_get(self):
    return next((i for i,v in enumerate(histories(self,None)) if v[0]==self.cultivation_history),0)


def history_set(self,index):
    values=histories(self,None)
    if not 0<=index<len(values):raise ValueError('복원할 보관 설정을 명시적으로 선택하세요.')
    self.cultivation_history='' if index==0 else values[index][0]


PROPERTIES.update(cultivation_history_selection=bpy.props.EnumProperty(name='보관 원본',items=histories,get=history_get,set=history_set),cultivation_history=bpy.props.StringProperty(default=''))
LABELS={'dike_height':'둑 높이','dike_width':'둑 폭','row_spacing':'작물 열 간격','plant_spacing':'열 내부 식재 간격','crop_height':'작물 높이','center_x':'필지 중심 · 로컬 X','center_y':'필지 중심 · 로컬 Y','width':'사각 필지 폭','depth':'사각 필지 깊이'}
PROPERTIES.update({'cultivation_'+k:bpy.props.StringProperty(name='작물 시드 · 정수',default='42') if k=='seed' else bpy.props.BoolProperty(name='지형 추종 · 다각형 경작으로 명시 전환',default=False) if k=='follow_terrain' else bpy.props.FloatProperty(name='작물 줄 방향 · 로컬 Z',subtype='ANGLE',min=-3.141592653589793,max=3.141592653589793,default=0.) if k=='row_yaw' else bpy.props.FloatProperty(name=LABELS[k],precision=3) for k in FIELDS})
