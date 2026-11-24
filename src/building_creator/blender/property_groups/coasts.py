import bpy
from building_creator.application.commands.coasts import FIELDS

_items=[]
_development_items=[]


ENVIRONMENT_KINDS=(
    ('NONE','거주지 (기본)','비탈진 거주지 환경'),
    ('VALLEY','계곡','수계·폭포·숲 경사 계곡 환경'),
    ('SEA','바다·해안','해변·얕은 물·파도 해안 환경'),
    ('MOUNTAIN','산','능선·등고 도로·고도 식생 산악 환경'),
    ('COUNTRYSIDE','시골','경작 필지·수로·농가 시골 환경'),
    ('COMMERCIAL','상업지','교차로·상가·광장·보도 시설 상업지 환경'),
    ('INDUSTRIAL','공단','공장·하역 마당·담장·전력 공단 환경'),
    ('GREEN','녹지','산책로·수목 군락·휴게 녹지 환경'),
)
MIN_SIZES={
    'SEA':64.,
    'VALLEY':96.,
    'MOUNTAIN':96.,
    'COUNTRYSIDE':128.,
    'COMMERCIAL':128.,
    'GREEN':128.,
    'INDUSTRIAL':192.,
}


def development_choices(self,context):
    _development_items[:]=ENVIRONMENT_KINDS
    return _development_items


def development_kind_changed(self,context):
    minimum=MIN_SIZES.get(self.development_kind)
    if minimum is not None and self.size<minimum:
        self.size=minimum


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
            'development_kind':bpy.props.EnumProperty(name='환경 유형',items=development_choices,update=development_kind_changed,options={'SKIP_SAVE'})}
PROPERTIES.update({'coast_'+field:bpy.props.FloatProperty(name=label,default=value,precision=3) for field,label,value in zip(FIELDS,LABELS,DEFAULTS)})
