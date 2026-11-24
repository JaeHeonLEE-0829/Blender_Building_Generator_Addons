import bpy
from building_creator.application.commands.coasts import FIELDS

_items=[]
_development_items=[]


def development_choices(self,context):
    from building_creator.blender.environment_runtime import _development_regions
    labels={'VALLEY':'계곡','SEA':'바다','MOUNTAIN':'산','COUNTRYSIDE':'시골','COMMERCIAL':'상업지','GREEN':'녹지','INDUSTRIAL':'공단'}
    values=[('NONE','기존 거주지 시작','')]
    values.extend((kind,labels[kind]+' · 비활성 개발','별도 개발 프로세스의 초기 검증 전용') for kind in sorted(_development_regions) if kind in labels)
    _development_items[:]=values;return _development_items


def choices(self,context):
    from building_creator.blender.adapters.environment import load_environment
    env=load_environment(context.scene) if context else None
    values=[('NONE','명시적으로 해안 선택','')]
    if env:values.extend((cid,cid,'구역 '+c['region_id']) for cid,c in sorted(env.data.get('coasts',{}).items()))
    _items[:]=values;return _items


def selected(self,context):
    self.coast_id='' if self.coast_selection=='NONE' else self.coast_selection


LABELS=('수위','해변 폭','해변 높이','육지 기울기','얕은 물 폭','얕은 물 깊이','외해 전이 폭','외해 깊이','파도 최대 진폭','파장','파도 속도')
DEFAULTS=(0.,8.,1.1,.06,12.,2.5,28.,14.,.35,10.,1.2)
PROPERTIES={'coast_selection':bpy.props.EnumProperty(name='기존 해안',items=choices,update=selected),
            'coast_id':bpy.props.StringProperty(default=''),
            'development_kind':bpy.props.EnumProperty(name='개발 환경 초안',items=development_choices,options={'SKIP_SAVE'})}
PROPERTIES.update({'coast_'+field:bpy.props.FloatProperty(name=label,default=value,precision=3) for field,label,value in zip(FIELDS,LABELS,DEFAULTS)})
