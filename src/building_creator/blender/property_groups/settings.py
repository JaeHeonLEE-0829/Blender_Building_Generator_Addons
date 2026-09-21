import bpy
from bpy.props import StringProperty,IntProperty,FloatProperty,FloatVectorProperty,BoolProperty,EnumProperty
from building_creator.profiles.authoring import STAGES
from building_creator.ui.localization.strings import tr

_asset_enum_strings={}


def registered_asset_items(self,context):
    from building_creator.blender.adapters.assets import registry
    result=[('NONE','Choose an asset / 에셋 선택','')]
    for asset in registry().all():
        data=asset.to_dict(); key=data['asset_id']+'@'+data['version']
        title=data['display_name']
        if isinstance(title,dict):
            title=title.get('ko' if self.language=='KO' else 'en',next(iter(title.values())))
        entry=(key,title+' · '+data['version'],data['semantic'])
        # Blender keeps references to callback strings; retain them without retaining bpy IDs.
        _asset_enum_strings[entry]=entry
        result.append(_asset_enum_strings[entry])
    return result


def stage_items(self,context):
    return [(s,tr(s,self.language),'') for s in STAGES]


class BCSettings(bpy.types.PropertyGroup):
    language: EnumProperty(items=[('KO','한국어',''),('EN','English','')],default='KO')
    profile: EnumProperty(items=[('APARTMENT','Apartment / 아파트',''),('HOUSE','House / 주택',''),
                               ('FACTORY','Factory / 공장',''),('TRADITIONAL','Traditional / 전통',''),('CUSTOM','Custom / 사용자','')])
    building_id: StringProperty()
    pack_directory: StringProperty(name='Data pack directory / 데이터 팩 폴더',subtype='DIR_PATH')
    pack_id: StringProperty(name='Loaded pack ID / 로드된 팩 ID')
    pack_profile_id: StringProperty(name='Profile ID / 프로파일 ID')
    stage: EnumProperty(items=stage_items)
    floors: IntProperty(default=5,min=1,max=200)
    floor_height: FloatProperty(default=2.8,min=.5,max=30)
    width: FloatProperty(default=18,min=2,max=1000)
    depth: FloatProperty(default=10,min=2,max=1000)
    bays: IntProperty(default=4,min=1,max=100)
    seed: IntProperty(default=1,min=0)
    slope: FloatProperty(default=0,min=0,max=75)
    balcony: BoolProperty(default=True)
    vegetation: IntProperty(default=4,min=0,max=25000)
    aging: FloatProperty(default=.15,min=0,max=1)
    energy: FloatProperty(default=80,min=0,max=100000)
    color: FloatVectorProperty(size=4,subtype='COLOR',default=(.62,.64,.67,1),min=0,max=1)
    damage: BoolProperty(default=False)
    mode: EnumProperty(items=[('AUTO','Auto / 자동',''),('EXACT','Exact / 정확 지정',''),('MANUAL','Manual / 수동','')])
    help_detail: EnumProperty(items=[('BRIEF','Brief / 간략',''),('DETAILED','Detailed / 자세히','')])
    search: StringProperty()
    bookmarks: StringProperty(default='[]')
    last_message: StringProperty()
    overlay: BoolProperty(default=False)
    snap_roles: StringProperty(default='',description='Comma-separated semantic anchor roles; empty accepts all roles')
    snap_distance: FloatProperty(default=5,min=.001,max=10000,subtype='DISTANCE')
    asset_choice: EnumProperty(items=registered_asset_items)


PARAMETERS={'floors':'building.floor_count','floor_height':'building.floor_height','width':'site.width',
            'depth':'site.depth','bays':'facade.bays','seed':'building.seed','slope':'roof.slope',
            'balcony':'balcony.enabled','vegetation':'vegetation.count','aging':'aging.strength',
            'energy':'lighting.energy','color':'material.color','damage':'destruction.enabled','mode':'authoring.mode'}


def parameter_values(settings,baseline=None):
    import struct
    values={key:list(getattr(settings,prop)) if prop=='color' else getattr(settings,prop) for prop,key in PARAMETERS.items()}
    def proxy(value):
        if isinstance(value,list):
            return [proxy(v) for v in value]
        return struct.unpack('f',struct.pack('f',value))[0] if type(value) is float else value
    for key,original in (baseline or {}).items():
        if key in values and values[key]==proxy(original):
            values[key]=original
    return values


def synchronize(settings,blueprint):
    settings.building_id=blueprint.building_id
    p=blueprint.to_dict()['parameters']
    for prop,key in PARAMETERS.items():
        if key in p:
            setattr(settings,prop,p[key])
