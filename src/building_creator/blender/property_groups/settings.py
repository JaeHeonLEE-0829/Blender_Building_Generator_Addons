import bpy
from bpy.props import StringProperty,IntProperty,FloatProperty,FloatVectorProperty,BoolProperty,EnumProperty,PointerProperty
from building_creator.profiles.authoring import STAGES
from building_creator.ui.localization.strings import tr
from building_creator.blender.architecture_ui import footprint_items,FACE_ITEMS
from building_creator.profiles.architecture import STYLES

_asset_enum_strings={}


def site_source_poll(self,obj):
    return obj is not None and obj.type in {'MESH','CURVE'} and not obj.get('bc_building_id')


def asset_source_poll(self,obj):
    return obj is not None and obj.type=='MESH' and not obj.get('bc_building_id')


def asset_target_poll(self,obj):
    return obj is not None and obj.type=='MESH' and bool(obj.get('bc_building_id')) and bool(obj.get('bc_component_id'))


def registered_asset_items(self,context):
    from building_creator.blender.adapters.assets import registry
    result=[('NONE','Choose an asset / 에셋 선택','')]
    for asset in registry().all():
        data=asset.project('asset_id','version','display_name','semantic'); key=data['asset_id']+'@'+data['version']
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


def profile_update(self,context):
    from building_creator.operators.presets import profile_changed
    profile_changed(self,context)


def preset_items(self,context):
    from building_creator.blender.persistence.presets import items
    return items(self,context)


class BCSettings(bpy.types.PropertyGroup):
    language: EnumProperty(items=[('KO','한국어',''),('EN','English','')],default='KO')
    profile: EnumProperty(items=[('APARTMENT','Apartment / 아파트',''),('HOUSE','House / 주택',''),
                               ('FACTORY','Factory / 공장',''),('TRADITIONAL','Traditional / 전통',''),('CUSTOM','Custom / 사용자','')],
                          update=profile_update)
    new_profile: EnumProperty(items=[('APARTMENT','아파트',''),('HOUSE','주택',''),('FACTORY','공장',''),
                                    ('TRADITIONAL','전통',''),('CUSTOM','사용자','')])
    architectural_style: EnumProperty(name='건축 양식 / Architecture',
        items=[('LEGACY','용도 기본형 / Profile default','선택한 건물 용도의 기본 건축 구성으로 돌아갑니다. 변경 적용으로 확정합니다')]+[
            (k,v['label'],v['scope']) for k,v in STYLES.items()],default='LEGACY',
        description='용도와 별개인 조립 규칙입니다. 미리보기 또는 변경 적용으로 확인하세요')
    archetype: EnumProperty(name='평면 / Footprint',items=footprint_items,default=0)
    kit_detail: EnumProperty(name='형태 확인 / Detail',
        items=[('DETAILED','상세 건물','벽·창호·차양·난간을 조립합니다'),
               ('BLOCKOUT','가벼운 블록아웃','평면·높이·후퇴만 확인합니다. 적용은 명시적으로 실행됩니다')])
    kit_ground_height: FloatProperty(name='1층 높이 (m)',default=3.4,min=2.6,max=7)
    kit_bay_width: FloatProperty(name='반복 간격 (m)',default=3.2,min=1.5,max=6)
    kit_window_module: EnumProperty(name='창호 모듈',
        items=[('STYLE','양식 기본',''),('SLIDING','미닫이 창',''),('LATTICE','격자 창',''),('DEEP','깊은 프리캐스트 창','')],
        default='STYLE')
    wing_width: FloatProperty(name='날개 폭 (m)',default=4.5,min=2,max=50)
    bar_depth: FloatProperty(name='앞쪽 가로동 깊이 (m)',default=4.5,min=2,max=50)
    wing_drop: IntProperty(name='한쪽 날개 낮추기 (층)',description='L은 왼쪽, U는 오른쪽 날개를 낮춥니다',default=0,min=0,max=39)
    setback_floors: IntProperty(name='후퇴하는 상층 수',default=0,min=0,max=39)
    upper_setback: FloatProperty(name='상층 후퇴 거리 (m)',default=1,min=.8,max=8)
    kit_rooftop: BoolProperty(name='출입문이 있는 옥탑',default=True)
    kit_version: IntProperty(name='양식 조립 규칙',default=1,min=1,max=2)
    kit_ground_use: EnumProperty(name='1층 구성',items=[('AUTO','용도에 맞게','주택은 주거, 아파트는 로비, 사용자는 상점'),
        ('RESIDENTIAL','주거용 출입구',''),('LOBBY','공동 현관·로비',''),('SHOP','상점·쇼윈도','')],default='AUTO')
    kit_facade_detail: BoolProperty(name='창 주변·층별 마감',default=True)
    kit_services: BoolProperty(name='빗물받이·외부 설비',default=True)
    kit_variation: FloatProperty(name='강조 부품 비율',description='층과 창의 정렬을 유지하며 난간·설비를 일부 구간에 배치합니다',default=.35,min=0,max=1)
    kit_roof_pitch: FloatProperty(name='주택 지붕 경사 (°)',default=28,min=10,max=45)
    kit_eave: FloatProperty(name='처마 돌출 (m)',default=.45,min=0,max=.45)
    building_preset: EnumProperty(items=preset_items)
    building_id: StringProperty()
    pack_directory: StringProperty(name='Data pack directory / 데이터 팩 폴더',subtype='DIR_PATH')
    pack_id: StringProperty(name='Loaded pack ID / 로드된 팩 ID')
    pack_profile_id: StringProperty(name='Profile ID / 프로파일 ID')
    stage: EnumProperty(items=stage_items)
    floors: IntProperty(name='Floors / 층수',description='Number of building floors / 건물 층수입니다',default=5,min=1,max=200)
    floor_height: FloatProperty(name='Floor height / 층 높이',description='Height of one floor in meters / 한 층의 높이입니다',default=2.8,min=.5,max=30,subtype='DISTANCE')
    width: FloatProperty(name='Width / 폭',description='Default site/building width / 기본 대지·건물 폭입니다',default=18,min=2,max=1000,subtype='DISTANCE')
    depth: FloatProperty(name='Depth / 깊이',description='Default site/building depth / 기본 대지·건물 깊이입니다',default=10,min=2,max=1000,subtype='DISTANCE')
    bays: IntProperty(name='Facade bays / 입면 베이 수',description='Number of repeated facade cells on a typical side / 일반 입면의 반복 셀 수입니다',default=4,min=1,max=100)
    seed: IntProperty(name='Seed / 시드',description='Deterministic variation seed; it does not increase building size / 결정론적 변형 시드이며 건물 크기를 늘리지 않습니다',default=1,min=0,max=2147483647)
    show_advanced: BoolProperty(name='Detail settings / 디테일 설정',description='Show guided intermediate controls before expert JSON / 전문가 JSON 전 단계의 직관적 설정을 표시합니다',default=False)
    site_source: PointerProperty(name='Boundary source / 경계 소스',description='Pick or search an independent Mesh or closed Poly/Bezier curve / 독립 메시 또는 닫힌 Poly/Bezier 커브를 선택하거나 이름으로 검색합니다',type=bpy.types.Object,poll=site_source_poll)
    asset_source: PointerProperty(name='Asset source / 에셋 원본',description='Pick or search an independent mesh to register as an asset / 등록할 독립 메시를 선택하거나 이름으로 검색합니다',type=bpy.types.Object,poll=asset_source_poll)
    asset_target: PointerProperty(name='Asset target / 에셋 적용 대상',description='Pick or search a managed mesh component that will receive the exact asset / 정확 지정 에셋을 적용할 관리 메시 구성요소를 선택합니다',type=bpy.types.Object,poll=asset_target_poll)
    job_running: BoolProperty(default=False,options={'HIDDEN'})
    job_progress: FloatProperty(default=0,min=0,max=1,options={'HIDDEN'})
    job_status: StringProperty(default='',options={'HIDDEN'})
    site_setback: FloatProperty(name='Setback / 대지 이격',description='Inset the generated footprint from the selected/site boundary / 선택·기본 경계에서 생성 평면을 안쪽으로 이격합니다',default=0,min=0,max=100,subtype='DISTANCE')
    site_orientation: FloatProperty(name='Orientation / 방향 각도',description='Rotate the footprint in degrees / 평면을 도 단위로 회전합니다',default=0,min=-180,max=180)
    massing_taper: FloatProperty(name='Taper / 상부 축소',description='Gradually shrink upper floors / 상부 층으로 갈수록 매스를 축소합니다',default=0,min=0,max=.8)
    massing_offset: FloatProperty(name='Floor offset / 층별 오프셋',description='Shift each higher floor along building X / 위층마다 건물 X축으로 이동합니다',default=0,min=-100,max=100,subtype='DISTANCE')
    podium: BoolProperty(name='Podium / 포디움',description='Add a lower podium mass / 저층 포디움 매스를 추가합니다',default=False)
    mechanical: BoolProperty(name='Mechanical floor / 기계층',description='Add a rooftop mechanical mass / 옥상 기계층 매스를 추가합니다',default=False)
    penthouse: BoolProperty(name='Penthouse / 옥탑',description='Add a rooftop penthouse mass / 옥탑 매스를 추가합니다',default=False)
    columns_enabled: BoolProperty(name='Structural columns / 구조 기둥',description='Generate structural proxy columns in the main mass / 주 매스에 구조 프록시 기둥을 생성합니다',default=True)
    column_width: FloatProperty(name='Column width / 기둥 폭',description='Width of structural proxy columns / 구조 프록시 기둥의 폭입니다',default=.12,min=.02,max=5,subtype='DISTANCE')
    column_inset: FloatProperty(name='Column inset / 기둥 안쪽 이격',description='Inset columns from the footprint edge / 기둥을 평면 외곽에서 안쪽으로 배치합니다',default=.2,min=.01,max=10,subtype='DISTANCE')
    facade_linked: BoolProperty(name='Link facades / 입면 설정 연결',description='Use common facade controls on all sides / 모든 방향 입면에 공통 설정을 사용합니다',default=True)
    window_width: FloatProperty(name='Window width / 창 폭',description='Target automatic window width; final width is clamped to its bay / 자동 창의 목표 폭이며 베이 폭을 넘지 않도록 제한됩니다',default=1.8,min=.05,max=50,subtype='DISTANCE')
    window_height: FloatProperty(name='Window height / 창 높이',description='Target automatic window height / 자동 창의 목표 높이입니다',default=1.5,min=.05,max=50,subtype='DISTANCE')
    door_width: FloatProperty(name='Door width / 문 폭',description='Target main/service door width / 출입문의 목표 폭입니다',default=1.8,min=.05,max=50,subtype='DISTANCE')
    door_height: FloatProperty(name='Door height / 문 높이',description='Target main/service door height / 출입문의 목표 높이입니다',default=2.2,min=.05,max=50,subtype='DISTANCE')
    door_design: EnumProperty(items=[('SIMPLE','기존 단순형 / Simple',''),('PROFILE','유형별 상세 출입문 / Detailed profile door','')],
                             default='SIMPLE')
    entrance_facade: EnumProperty(name='주 출입구 면 / Entrance face',description='안정적인 면 ID를 선택합니다. 뷰포트에서 벽·창을 선택해 지정할 수도 있습니다',items=FACE_ITEMS,default='front')
    entrance_bay: IntProperty(name='Entrance bay / 출입구 베이',description='0 uses the center bay; otherwise choose a 1-based bay index / 0은 중앙 베이 자동 선택, 그 외에는 1부터 시작하는 베이 번호입니다',default=0,min=0,max=100)
    entrance_canopy: BoolProperty(name='Entrance canopy / 출입구 캐노피',description='Add a canopy above the main entrance / 주 출입구 위에 캐노피를 생성합니다',default=False)
    frame: FloatProperty(name='Frame thickness / 프레임 두께',description='Window/door frame thickness; automatic generation keeps it within valid dimensions / 창·문 프레임 두께이며 자동 생성 시 유효 크기로 제한됩니다',default=.07,min=.001,max=5,subtype='DISTANCE')
    mullions: IntProperty(name='Mullions / 창살 수',description='Number of vertical mullions in automatic windows / 자동 창의 세로 창살 개수입니다',default=1,min=0,max=32)
    roof_parapet: FloatProperty(name='Parapet height / 파라펫 높이',description='Flat-roof parapet height / 평지붕 파라펫 높이입니다',default=.6,min=0,max=10,subtype='DISTANCE')
    fixture_type: EnumProperty(name='Fixture type / 설비 종류',description='Automatic exterior/roof fixture family / 자동 외부·옥상 설비 종류입니다',items=[('AC','AC',''),('VENT','Vent / 환기',''),('METER','Meter / 계량기',''),('CCTV','CCTV',''),('ANTENNA','Antenna / 안테나','')],default='AC')
    mep_radius: FloatProperty(name='Route radius / 배관·배선 반경',description='Radius/thickness of the generated MEP route / 생성되는 MEP 경로의 반경·두께입니다',default=.06,min=.005,max=2,subtype='DISTANCE')
    mep_support_spacing: FloatProperty(name='Support spacing / 지지대 간격',description='Maximum spacing between route supports / 경로 지지대 사이의 최대 간격입니다',default=1.5,min=.1,max=20,subtype='DISTANCE')
    material_style: EnumProperty(name='Material style / 재질 방식',description='Choose NPR, Hybrid or PBR shading behavior / NPR·혼합·PBR 재질 방식을 선택합니다',items=[('NPR','NPR',''),('HYBRID','Hybrid / 혼합',''),('PBR','PBR','')],default='HYBRID')
    material_mapping: EnumProperty(name='Mapping / 매핑',description='Coordinate source for procedural material mapping / 절차적 재질 매핑에 사용할 좌표 방식입니다',items=[('UV','UV',''),('OBJECT','Object / 오브젝트',''),('GENERATED','Generated / 생성 좌표',''),('TRIPLANAR','Triplanar / 트라이플래너','')],default='OBJECT')
    material_roughness: FloatProperty(name='Roughness / 거칠기',description='Base material roughness / 기본 재질 거칠기입니다',default=.65,min=0,max=1)
    material_metallic: FloatProperty(name='Metallic / 금속성',description='Base material metallic value / 기본 재질 금속성입니다',default=0,min=0,max=1)
    aging_kind: EnumProperty(name='Aging type / 노후 유형',description='Surface-only aging mask; structural destruction is separate / 표면 노후 마스크이며 구조 파괴와는 별개입니다',items=[('DIRT','Dirt / 먼지',''),('RUST','Rust / 녹',''),('LEAK','Leak / 누수',''),('STAIN','Stain / 얼룩',''),('PAINT_WEAR','Paint wear / 도장 마모',''),('CRACK','Crack / 표면 균열','')],default='DIRT')
    vegetation_spacing: FloatProperty(name='Plant spacing / 식재 간격',description='Minimum approximate spacing between generated vegetation placements / 생성 식생 사이의 최소 근사 간격입니다',default=1.2,min=.1,max=50,subtype='DISTANCE')
    vegetation_setback: FloatProperty(name='Plant setback / 식재 이격',description='Keep vegetation away from the site boundary / 식생을 대지 경계에서 이격합니다',default=1.2,min=0,max=100,subtype='DISTANCE')
    window_glow: FloatProperty(name='Window glow / 창문 발광',description='Emission strength used by window/interior proxies / 창문·내부 프록시 발광 강도입니다',default=.25,min=0,max=100)
    destruction_state: EnumProperty(name='Damage state / 손상 상태',description='Non-destructive authored damage state; simulation build remains explicit / 비파괴 손상 상태이며 시뮬레이션 구축은 별도 실행입니다',items=[('SURFACE','Surface / 표면',''),('CRACK','Crack / 균열',''),('SPALL','Spall / 박락',''),('BREACH','Breach / 파공',''),('COLLAPSE','Collapse / 붕괴','')],default='SURFACE')
    destruction_severity: FloatProperty(name='Damage severity / 손상 강도',description='Intensity of the authored damage pattern / 작성된 손상 패턴의 강도입니다',default=.5,min=0,max=1)
    slope: FloatProperty(name='Roof slope / 지붕 경사',description='Roof slope in degrees / 지붕 경사 각도입니다',default=0,min=0,max=75)
    balcony: BoolProperty(name='Balconies / 발코니',description='Enable automatic residential balconies / 자동 주거 발코니를 생성합니다',default=True)
    vegetation: IntProperty(name='Plant count / 식재 수',description='Requested vegetation placement count / 요청할 식생 배치 개수입니다',default=4,min=0,max=25000)
    aging: FloatProperty(name='Surface aging / 표면 노후도',description='Strength of non-structural surface aging / 비구조적 표면 노후 효과 강도입니다',default=.15,min=0,max=1)
    energy: FloatProperty(name='Light energy / 조명 밝기',description='Default generated light energy / 생성 조명의 기본 밝기입니다',default=80,min=0,max=100000)
    color: FloatVectorProperty(name='Wall color / 외벽 색상',description='Base wall color / 기본 외벽 색상입니다',size=4,subtype='COLOR',default=(.62,.64,.67,1),min=0,max=1)
    damage: BoolProperty(name='Damage layer / 손상 레이어',description='Enable authored non-destructive damage / 비파괴 손상 레이어를 활성화합니다',default=False)
    mode: EnumProperty(name='Authoring mode / 제작 모드',description='AUTO regenerates procedural slots; EXACT/MANUAL preserve explicit authored state / AUTO는 절차 생성을 갱신하고 EXACT·MANUAL은 명시 상태를 보존합니다',items=[('AUTO','Auto / 자동',''),('EXACT','Exact / 정확 지정',''),('MANUAL','Manual / 수동','')])
    design_tab: EnumProperty(items=[('BUILDING','건물 / Building',''),('OPENINGS','창문·문 / Windows & doors',''),
        ('ROOF','옥상 / Rooftop',''),('LANDSCAPE','조경 / Landscape',''),('SURFACE','벽·재질 / Walls & materials',''),
        ('FINISH','조명·내보내기 / Lights & export','')],default='BUILDING')
    show_control_help: BoolProperty(default=True)
    roof_design: EnumProperty(items=[('MINIMAL','기본 / Minimal',''),('RESIDENTIAL','주거형 / Residential',''),
                                    ('SERVICE','설비형 / Service','')],default='MINIMAL')
    roof_access: BoolProperty(default=True)
    roof_tank: BoolProperty(default=True)
    roof_equipment: IntProperty(default=3,min=0,max=12)
    roof_screens: BoolProperty(default=False)
    roof_walkway: BoolProperty(default=True)
    vegetation_style: EnumProperty(name='잎 표현 방식',items=[
        ('CLASSIC','단순 블록 수관 / Block canopy','가벼운 블록 형태의 나무입니다'),
        ('URBAN','둥근 덩어리 수관 / Solid canopy','잎을 닫힌 덩어리 메시로 표현합니다. 회화형의 개별 잎 표현과 다릅니다'),
        ('PAINTERLY','회화형 잎·수풀 / Painterly foliage','기존 회화형 조경입니다. 잎 카드·투명 마스크·부드러운 법선으로 나무와 수풀을 표현합니다')],
        default='CLASSIC',description='나무와 수풀의 잎 형상을 선택합니다. 배치 방식·색상·크기와 별개의 설정입니다')
    vegetation_density: FloatProperty(default=1,min=.4,max=2)
    vegetation_wind: FloatProperty(default=0,min=0,max=.25,subtype='DISTANCE')
    vegetation_planters: BoolProperty(default=True)
    vegetation_layout: EnumProperty(items=[('SCATTER','자유 배치 / Scatter',''),('STREET','가로변 / Street','')],default='SCATTER')
    vegetation_scale: FloatProperty(default=1,min=.25,max=3)
    vegetation_variation: FloatProperty(default=.18,min=0,max=.35,subtype='FACTOR')
    vegetation_palette: EnumProperty(items=[('CITY','도시 청록 / City green',''),('GARDEN','정원 녹색 / Garden',''),
                                           ('AUTUMN','가을 / Autumn','')],default='CITY')
    vegetation_quality: EnumProperty(items=[('STANDARD','표준 / Standard',''),('LOW','게임용 간소화 / Low','')],default='STANDARD')
    vegetation_kind: EnumProperty(name='식물 구성',items=[('MIXED','혼합 식재','나무·관목·풀을 아래 비중으로 섞습니다'),('TREE','나무만','가로수만 배치합니다'),('SHRUB','관목만','낮은 관목만 배치합니다'),('GRASS','풀·초화만','풀과 초화 구역만 배치합니다')])
    vegetation_tree_weight: FloatProperty(name='나무 비중',default=60,min=0,max=100,description='혼합 식재에서 나무가 선택될 상대 비중입니다. 0이면 나무를 제외합니다')
    vegetation_shrub_weight: FloatProperty(name='관목 비중',default=20,min=0,max=100,description='혼합 식재에서 관목이 선택될 상대 비중입니다')
    vegetation_grass_weight: FloatProperty(name='풀·초화 비중',default=20,min=0,max=100,description='혼합 식재에서 풀·초화가 선택될 상대 비중입니다')
    vegetation_tree_height: FloatProperty(name='나무 높이 배율',default=1,min=.5,max=2.5,description='나무의 세로 크기만 바꿉니다. 1은 기본 높이이며 화단 높이는 유지합니다')
    vegetation_tree_width: FloatProperty(name='나무 폭 배율',default=1,min=.5,max=2.5,description='나무의 가로 크기를 바꿉니다. 수관이 넓어지면 배치 여유 공간도 커집니다')
    vegetation_shrub_scale: FloatProperty(name='관목 크기 배율',default=1,min=.5,max=2.5,description='관목 식물만 확대·축소합니다. 화단 크기는 유지합니다')
    vegetation_grass_scale: FloatProperty(name='풀·초화 크기 배율',default=1,min=.5,max=2.5,description='풀과 초화 식물만 확대·축소합니다')
    vegetation_planter_height: FloatProperty(name='화단 받침 높이 (m)',default=.38,min=.05,max=1.5,subtype='DISTANCE',description='받침 높이를 바꾸고 그 위의 식물도 함께 올립니다')
    vegetation_band: FloatProperty(name='식재 띠 너비 (m)',default=2,min=0,max=50,subtype='DISTANCE',description='건물 바깥으로 식재할 영역의 폭입니다. 가로변 배치에서는 폭이 충분하면 여러 줄을 만듭니다')
    vegetation_side: EnumProperty(name='배치할 방향',items=[('ALL','건물 둘레 전체','안쪽 벽 주변도 공간이 충분하면 포함합니다'),('FRONT','건물 앞쪽','평면 그림의 아래쪽 외곽입니다'),('BACK','건물 뒤쪽','뒤쪽 최외곽 벽 주변입니다'),('LEFT','건물 왼쪽','왼쪽 최외곽 벽 주변입니다'),('RIGHT','건물 오른쪽','오른쪽 최외곽 벽 주변입니다')])
    vegetation_entrance_space: FloatProperty(name='출입구 추가 여유 (m)',default=0,min=0,max=20,subtype='DISTANCE',description='문 앞의 기본 통행 공간을 좌우·앞뒤로 더 넓힙니다')
    vegetation_seed: IntProperty(name='조경 배치 시드',default=0,min=0,max=2147483647,description='건물은 유지하면서 조경의 자유 배치·크기·모양 변형만 바꿉니다')
    glass_color: FloatVectorProperty(size=4,subtype='COLOR',default=(.08,.17,.23,1),min=0,max=1)
    frame_color: FloatVectorProperty(size=4,subtype='COLOR',default=(.16,.18,.2,1),min=0,max=1)
    roof_color: FloatVectorProperty(size=4,subtype='COLOR',default=(.25,.2,.18,1),min=0,max=1)
    wall_roughness: FloatProperty(default=.65,min=0,max=1)
    glass_roughness: FloatProperty(default=.15,min=0,max=1)
    surface_version: IntProperty(name='재질 시스템 / Surface system',default=2,min=1,max=2)
    wall_texture: EnumProperty(items=[('SMOOTH','기본 도장 / Smooth',''),('PLASTER','미장 / Plaster',''),
        ('BRICK','벽돌 / Brick',''),('CONCRETE','콘크리트 / Concrete',''),('STONE','석재 / Stone',''),
        ('WOOD','목재 / Wood',''),('TILE','타일 / Tile',''),('IMAGE','이미지 / Image textures',''),
        ('TRIM','공유 트림시트 / Shared trim sheet','')],default='SMOOTH')
    texture_scale: FloatProperty(default=6,min=.1,max=100)
    texture_strength: FloatProperty(default=.25,min=0,max=1)
    texture_width: FloatProperty(default=.6,min=.03,max=20,subtype='DISTANCE')
    texture_height: FloatProperty(default=.24,min=.03,max=20,subtype='DISTANCE')
    texture_grout: FloatProperty(default=.012,min=0,max=.2,subtype='DISTANCE')
    texture_contrast: FloatProperty(default=.65,min=0,max=1)
    texture_relief: FloatProperty(default=.008,min=0,max=.1,subtype='DISTANCE')
    texture_variation: FloatProperty(default=.22,min=0,max=1)
    texture_rotation: FloatProperty(default=0,min=-180,max=180)
    texture_normal_strength: FloatProperty(default=1,min=0,max=2)
    texture_color_image: StringProperty(subtype='FILE_PATH')
    texture_roughness_image: StringProperty(subtype='FILE_PATH')
    texture_normal_image: StringProperty(subtype='FILE_PATH')
    texture_height_image: StringProperty(subtype='FILE_PATH')
    texture_revision: StringProperty()
    trim_rows: IntProperty(default=6,min=1,max=16)
    trim_padding: FloatProperty(default=.004,min=0,max=.1)
    toon_steps: IntProperty(default=3,min=2,max=8)
    toon_shadow: FloatProperty(default=.48,min=.05,max=1)
    toon_lighting: EnumProperty(items=[('ART','고정 아트 조명 / Art lighting','Eevee + Cycles'),
                                      ('SCENE','장면 조명 / Scene lighting','Eevee only')],default='ART')
    help_detail: EnumProperty(items=[('BRIEF','Brief / 간략',''),('DETAILED','Detailed / 자세히','')])
    search: StringProperty()
    bookmarks: StringProperty(default='[]')
    last_message: StringProperty()
    overlay: BoolProperty(default=False)
    snap_roles: StringProperty(default='',description='Comma-separated semantic anchor roles; empty accepts all roles')
    snap_distance: FloatProperty(default=5,min=.001,max=10000,subtype='DISTANCE')
    asset_choice: EnumProperty(items=registered_asset_items)
    ui_mode: EnumProperty(
        name='화면 구성 / UI layout',
        items=[
            ('GUIDED','가이드 허브 / Guided hub','큰 그림부터 클릭 편집까지 한 화면에서 단계별로 안내합니다'),
            ('CLASSIC','전문가 전체 패널 / Classic panels','기존 24개 세부 도메인 패널을 모두 펼쳐 표시합니다'),
        ],
        default='GUIDED',
    )
    hub_stage: EnumProperty(
        name='제작 단계 / Authoring stage',
        items=[
            ('BIG_PICTURE','1 · 큰 그림','완성형 프리셋으로 전체 배경·마을·건물의 큰 틀을 먼저 만듭니다'),
            ('REFINE','2 · 클릭 편집','뷰포트에서 바꿀 대상을 클릭해 좁혀가며 다듬습니다'),
            ('LOOK_EXPORT','3 · 조명·완성','시간대 조명·분위기 합성·파일 내보내기로 마무리합니다'),
        ],
        default='BIG_PICTURE',
    )
    selection_zoom: EnumProperty(
        name='건물 선택 단위 / Selection zoom',
        items=[
            ('BUILDING','건물 전체','건물의 전체 크기·용도·양식·외벽 재질을 편집합니다'),
            ('PART','개별 부품 (창문·문·옥상)','클릭한 창문·문·벽면·옥상 부품만 골라 바꿉니다'),
        ],
        default='BUILDING',
    )
    show_detail_props: BoolProperty(
        name='세부 설정 펼치기 / Detailed controls',
        description='자주 쓰지 않는 정밀 수치 슬라이더를 추가로 펼칩니다',
        default=False,
    )
    live_update: BoolProperty(
        name='실시간 자동 반영 / Live update',
        description='수치를 조절하면 미리보기 확인 절차 없이 즉시 실제 3D 모델에 반영합니다',
        default=True,
    )
    last_theme_key: StringProperty(default='HILLSIDE_VILLAGE')


PARAMETERS={'floors':'building.floor_count','floor_height':'building.floor_height','width':'site.width',
            'depth':'site.depth','bays':'facade.bays','seed':'building.seed','slope':'roof.slope',
            'balcony':'balcony.enabled','vegetation':'vegetation.count','aging':'aging.strength',
            'energy':'lighting.energy','color':'material.color','damage':'destruction.enabled','mode':'authoring.mode',
            'site_setback':'site.setback','site_orientation':'site.orientation',
            'massing_taper':'massing.taper','massing_offset':'massing.offset','podium':'massing.podium',
            'columns_enabled':'structure.columns_enabled','column_width':'structure.column_width','column_inset':'structure.column_inset',
            'mechanical':'massing.mechanical','penthouse':'massing.penthouse','facade_linked':'facade.linked',
            'window_width':'window.width','window_height':'window.height','door_width':'door.width','door_height':'door.height',
            'entrance_facade':'entrance.facade','entrance_bay':'entrance.bay','entrance_canopy':'entrance.canopy',
            'frame':'window.frame','mullions':'window.mullions','roof_parapet':'roof.parapet','fixture_type':'fixture.type',
            'mep_radius':'mep.radius','mep_support_spacing':'mep.support_spacing','material_style':'material.style',
            'material_mapping':'material.mapping','material_roughness':'material.roughness','material_metallic':'material.metallic',
            'aging_kind':'aging.kind','vegetation_spacing':'vegetation.spacing','vegetation_setback':'vegetation.setback',
            'window_glow':'lighting.window_glow','destruction_state':'destruction.state','destruction_severity':'destruction.severity'}
PARAMETERS.update({'architectural_style':'building.style','archetype':'building.archetype',
    'kit_detail':'architecture.detail','kit_ground_height':'architecture.ground_height',
    'kit_bay_width':'architecture.bay_width','kit_window_module':'architecture.window_module',
    'wing_width':'architecture.wing_width','bar_depth':'architecture.bar_depth',
    'wing_drop':'architecture.wing_drop','setback_floors':'architecture.setback_floors',
    'upper_setback':'architecture.setback','kit_rooftop':'architecture.rooftop',
    'kit_version':'architecture.version','kit_ground_use':'architecture.ground_use',
    'kit_facade_detail':'architecture.facade_detail','kit_services':'architecture.services',
    'kit_variation':'architecture.detail_variation','kit_roof_pitch':'architecture.roof_pitch',
    'kit_eave':'architecture.eave'})
PARAMETERS.update({'vegetation_'+key:'vegetation.'+key for key in (
    'kind','tree_weight','shrub_weight','grass_weight','tree_height','tree_width','shrub_scale',
    'grass_scale','planter_height','side','seed')})
PARAMETERS.update(vegetation_band='vegetation.band_width',vegetation_entrance_space='vegetation.entrance_space')
PARAMETERS.update({'roof_design':'roof.design','roof_access':'roof.access','roof_tank':'roof.tank',
    'door_design':'door.design','vegetation_density':'vegetation.density','vegetation_wind':'vegetation.wind',
    'vegetation_planters':'vegetation.planters',
    'roof_equipment':'roof.equipment_count','roof_screens':'roof.screens','roof_walkway':'roof.walkway',
    'vegetation_style':'vegetation.style','vegetation_layout':'vegetation.layout','vegetation_scale':'vegetation.scale',
    'vegetation_variation':'vegetation.variation','vegetation_palette':'vegetation.palette','vegetation_quality':'vegetation.quality',
    'glass_color':'material.glass_color','frame_color':'material.frame_color','roof_color':'material.roof_color',
    'wall_roughness':'material.wall_roughness','glass_roughness':'material.glass_roughness',
    'wall_texture':'material.wall_texture','texture_scale':'material.texture_scale','texture_strength':'material.texture_strength'})
PARAMETERS.update({field:'material.'+field for field in (
    'surface_version','texture_width','texture_height','texture_grout','texture_contrast',
    'texture_relief','texture_variation','texture_rotation','texture_normal_strength',
    'texture_color_image','texture_roughness_image','texture_normal_image','texture_height_image','texture_revision',
    'trim_rows','trim_padding','toon_steps','toon_shadow','toon_lighting')})

from building_creator.ui.controls import CONTROLS
for _field,_words in CONTROLS.items():
    if _field in BCSettings.__annotations__:
        BCSettings.__annotations__[_field].keywords['description']=_words[3]+' / '+_words[2]


def _fallback(settings,prop,parameters):
    if prop=='surface_version':
        return 1
    if prop in ('wall_roughness','glass_roughness') and 'material.roughness' in parameters:
        return parameters['material.roughness']
    if prop=='roof_screens':
        return parameters.get('roof.design')=='SERVICE'
    definition=settings.bl_rna.properties[prop]
    return list(definition.default_array) if getattr(definition,'is_array',False) else definition.default


def parameter_values(settings,baseline=None):
    import struct
    values={key:list(getattr(settings,prop)) if getattr(settings.bl_rna.properties[prop],'is_array',False)
            else getattr(settings,prop) for prop,key in PARAMETERS.items()}
    def proxy(value):
        if isinstance(value,list):
            return [proxy(v) for v in value]
        return struct.unpack('f',struct.pack('f',value))[0] if type(value) is float else value
    for key,original in (baseline or {}).items():
        if key=='building.style' and original not in STYLES and values[key]=='LEGACY':
            values[key]=original
        if key in values and values[key]==proxy(original):
            values[key]=original
        elif key in ('massing.podium','massing.mechanical','massing.penthouse') and isinstance(original,dict):
            if values[key]:
                values[key]=original
    # Unexposed per-role defaults (e.g. glass roughness) are not global overrides.
    # Merely reopening a building must not turn untouched controls into edits.
    if baseline is not None:
        for prop,key in PARAMETERS.items():
            if key not in baseline:
                if prop=='roof_screens' and settings.roof_design!=baseline.get('roof.design','MINIMAL'):
                    continue
                if values[key]==proxy(_fallback(settings,prop,baseline)):
                    values.pop(key)
    return values


def synchronize(settings,blueprint):
    settings.building_id=blueprint.building_id
    p=blueprint.to_dict()['parameters']
    from building_creator.operators.presets import set_profile
    set_profile(settings,p['building.type'])
    for prop,key in PARAMETERS.items():
        if key in p:
            value=p[key]
            if prop=='architectural_style' and value not in STYLES:
                value='LEGACY'
            if prop in ('podium','mechanical','penthouse'):
                value=bool(value)
            setattr(settings,prop,value)
        else:
            setattr(settings,prop,_fallback(settings,prop,p))


def reset_setting(settings,prop):
    if prop not in PARAMETERS:
        raise ValueError('Unknown resettable parameter: '+prop)
    from building_creator.profiles.authoring import default_parameters
    defaults=default_parameters(settings.profile,seed=1)
    key=PARAMETERS[prop]
    if key not in defaults:
        raise ValueError('No built-in default for '+key)
    value=defaults[key]
    if isinstance(value,list):
        value=tuple(value)
    setattr(settings,prop,value)
    return value
