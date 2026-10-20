"""Bilingual control labels, search and effects, independent of Blender."""

# field: English label, Korean label, English effect, Korean effect
CONTROLS={
 'floors':('Floors','층수','Adds or removes repeated floors.','층을 늘리거나 줄입니다.'),
 'floor_height':('Floor height (m)','층 높이 (m)','Changes the height of each floor.','층 하나의 높이와 전체 건물 높이를 바꿉니다.'),
 'width':('Building width (m)','건물 폭 (m)','Widens the generated footprint. Captured boundaries retain their shape.','기본 평면의 좌우 폭입니다. 가져온 경계선은 형태를 유지합니다.'),
 'depth':('Building depth (m)','건물 깊이 (m)','Changes front-to-back footprint depth.','기본 평면의 앞뒤 길이를 바꿉니다.'),
 'site_orientation':('Rotation (degrees)','건물 회전 (도)','Rotates the footprint and its attached details.','건물 평면과 부착물을 함께 회전합니다.'),
 'site_setback':('Footprint inset (m)','평면 안쪽 여백 (m)','Shrinks the footprint from its boundary.','경계에서 안쪽으로 평면을 줄입니다.'),
 'massing_taper':('Narrow upper floors','상층 좁아짐','Higher values make upper floors narrower.','높일수록 위층의 폭과 깊이가 줄어듭니다.'),
 'massing_offset':('Shift per floor (m)','층마다 이동 (m)','Offsets each floor along the X axis.','위층으로 올라갈 때마다 X 방향으로 이동합니다.'),
 'bays':('Windows per side / floor','한 면·한 층 창 개수','More slots repeat smaller-spaced windows; entrance slots become doors.','창문 배치 칸을 늘립니다. 출입구 칸은 문으로 바뀝니다.'),
 'window_width':('Window width (m)','창문 폭 (m)','Widens each window and its wall opening.','창문과 벽의 개구부를 함께 넓힙니다.'),
 'window_height':('Window height (m)','창문 높이 (m)','Changes each window height.','창문 하나의 세로 크기를 바꿉니다.'),
 'frame':('Frame thickness (m)','창틀 두께 (m)','Thickens window and door frames.','창문과 문의 테두리를 두껍게 만듭니다.'),
 'mullions':('Vertical window bars','창 세로 분할 수','Adds vertical divisions inside a window.','창문 안의 세로 분할대를 늘립니다.'),
 'door_design':('Door design','출입문 디자인','Detailed doors follow the building profile: glazing, panel, shutter or lattice.','유형별 상세형은 유리문·패널문·셔터·격자문을 생성합니다.'),
 'entrance_facade':('Entrance side','출입구 방향','Moves the entrance, canopy, porch and lights together.','문·차양·현관·조명을 함께 해당 방향으로 옮깁니다.'),
 'entrance_bay':('Entrance slot','출입구 칸','Zero selects the central facade slot.','0은 중앙 칸을 자동 선택합니다.'),
 'entrance_canopy':('Entrance canopy','출입구 차양','Adds an entrance canopy with support columns.','출입구 앞에 기둥이 있는 차양을 추가합니다.'),
 'door_width':('Entrance width (m)','출입문 폭 (m)','Changes the entrance and its reserved access space.','출입문 폭과 통행 여유 공간을 바꿉니다.'),
 'door_height':('Entrance height (m)','출입문 높이 (m)','Changes entrance height.','출입문의 세로 크기를 바꿉니다.'),
 'balcony':('Balconies','발코니','Adds balconies to upper front windows.','정면 위층 창문에 발코니를 붙입니다.'),
 'slope':('Roof slope (degrees)','지붕 경사 (도)','Zero is flat. Sloped roofs do not place rooftop service modules.','0이면 평지붕입니다. 경사지붕에는 옥상 구조물을 배치하지 않습니다.'),
 'roof_parapet':('Parapet height (m)','옥상 난간벽 높이 (m)','Raises the solid perimeter wall on a flat roof.','평옥상 가장자리의 낮은 벽을 높입니다.'),
 'roof_design':('Rooftop design','옥상 구성','Choose the service layout for a flat roof.','평옥상의 출입실·설비 배치 구성을 선택합니다.'),
 'roof_access':('Rooftop access room','옥상 출입실','Adds a small access room with door and canopy.','문과 차양이 있는 옥상 출입실을 추가합니다.'),
 'roof_tank':('Water tank','물탱크','Places a cylindrical tank where space permits.','여유 공간에 원통형 물탱크를 배치합니다.'),
 'roof_equipment':('Equipment units','추가 설비 수','Requests this many HVAC units; tight sites may fit fewer.','냉난방 설비의 목표 수량입니다. 공간이 부족하면 배치 수가 줄어듭니다.'),
 'roof_screens':('Equipment screens','설비 가림판','Adds louvered sides around roof equipment.','설비 양옆에 가로 루버 가림판을 붙입니다.'),
 'roof_walkway':('Inspection pavers','점검 보도','Places inspection pavers in clear roof areas.','구조물이 없는 옥상 구역에 점검용 보도판을 배치합니다.'),
 'fixture_type':('Connected equipment','배관 연결 설비','Changes the primary equipment and connected pipe/cable type.','주 설비와 연결되는 배관·배선 종류를 바꿉니다.'),
 'mep_radius':('Pipe radius (m)','배관 반지름 (m)','Thickens the pipe; routing also reserves more clearance.','배관이 굵어지고 경로의 필요 여유 공간도 커집니다.'),
 'mep_support_spacing':('Support spacing (m)','배관 지지대 간격 (m)','Larger values place fewer supports.','높일수록 배관 지지대 수가 줄어듭니다.'),
 'vegetation_style':('Planting style','조경 스타일','Urban modules combine trees, shrubs, grasses and raised planters.','도시형은 가로수·관목·초화와 화단을 조합합니다.'),
 'vegetation':('Planting groups','조경 구역 수','Target count of complete planting modules, not individual leaves.','나뭇잎 개수가 아닌 화단·가로수 구역의 목표 개수입니다.'),
 'vegetation_layout':('Placement','배치 방식','Street follows footprint edges; scatter distributes freely.','가로변은 건물 가장자리를 따르고 자유 배치는 흩어서 배치합니다.'),
 'vegetation_scale':('Planting size','조경 크기 배율','Scales the complete module and its required clearance.','나무와 화단 크기, 필요한 여유 공간을 함께 조절합니다.'),
 'vegetation_variation':('Size variation','크기 차이','Adds deterministic size variation between planting modules.','구역마다 크기를 다르게 만듭니다. 같은 시드에서는 결과가 같습니다.'),
 'vegetation_palette':('Leaf palette','잎 색상','Changes shadow, midtone and highlight colors of leaf clusters.','수관 덩어리의 어두운 색·중간색·밝은 색을 함께 바꿉니다.'),
 'vegetation_quality':('Mesh detail','조경 메시 디테일','Low uses fewer canopy faces and grass blades for engine assets.','게임용은 수관 면 수와 풀잎 수를 줄입니다.'),
 'vegetation_density':('Leaf card density','잎 카드 밀도','Painterly only: controls card count, silhouette fullness and transparency cost.','회화형의 잎 카드 수입니다. 높이면 풍성해지고 투명 처리 비용이 증가합니다.'),
 'vegetation_wind':('Wind sway (m)','바람 흔들림 (m)','Painterly only: live Geometry Nodes sway; zero disables wind.','회화형에 실시간 Geometry Nodes 흔들림을 추가합니다. 0이면 정지합니다.'),
 'vegetation_planters':('Raised planters','화단 받침','Disable for free-standing trees, shrubs and meadow patches.','끄면 사각 화단 없이 나무·관목·풀밭을 생성합니다.'),
 'vegetation_spacing':('Minimum spacing (m)','최소 배치 간격 (m)','Larger values separate groups. Full canopy clearance is always reserved.','높일수록 구역 사이가 벌어집니다. 수관 크기의 여유 공간은 자동 확보합니다.'),
 'vegetation_setback':('Distance from building (m)','건물과의 여백 (m)','Moves planting outward from the building edge.','건물 가장자리에서 조경을 더 멀리 배치합니다.'),
 'color':('Wall color','외벽 색상','Changes walls only; glass, frames and foliage keep separate colors.','외벽 색상을 바꿉니다. 유리·창틀·조경은 별도로 조절합니다.'),
 'glass_color':('Glass color','유리 색상','Changes window glazing color.','창문 유리의 색상을 바꿉니다.'),
 'frame_color':('Frame color','창틀 색상','Changes frame and railing metal colors.','창틀과 난간 프레임의 색상을 바꿉니다.'),
 'roof_color':('Roof color','옥상 표면 색상','Changes the roof slab, parapet and access-room cap.','옥상 표면·난간벽·출입실 지붕의 색상을 바꿉니다.'),
 'wall_roughness':('Wall roughness','외벽 거칠기','Low is glossy; high is matte. Applies only to wall surfaces.','낮으면 반짝이고 높으면 무광입니다. 외벽에 적용됩니다.'),
 'glass_roughness':('Glass roughness','유리 거칠기','Low gives sharp reflections; high blurs them.','낮으면 반사가 선명하고 높으면 흐려집니다.'),
 'wall_texture':('Wall finish','외벽 표면 무늬','Procedural Blender finish; bake textures before engine export.','Blender 절차 표면입니다. 엔진으로 옮길 텍스처는 별도 베이크가 필요합니다.'),
 'texture_scale':('Pattern repeats','무늬 반복 수','Higher values make individual bricks or grains smaller.','높일수록 벽돌이나 표면 입자가 작아집니다.'),
 'texture_strength':('Pattern strength','무늬 강도','Controls the contrast and relief of the wall finish.','벽 무늬의 대비와 요철을 조절합니다.'),
 'material_style':('Shading style','재질 표현','Choose stylized, hybrid or physically based shading.','스타일화·혼합·물리 기반 표현을 선택합니다.'),
 'aging':('Wear / dirt amount','먼지·노후 강도','Higher values show stronger surface wear.','높일수록 표면의 먼지·노후 효과가 강해집니다.'),
 'aging_kind':('Wear type','노후 종류','Chooses dirt, leaks, rust or other wear masks.','먼지·누수·녹 등 표면 효과 종류를 선택합니다.'),
 'energy':('Exterior light power','외부 조명 밝기','Changes actual lights beside the entrance.','출입구 주변 실제 조명의 밝기를 바꿉니다.'),
 'window_glow':('Window glow','창문 발광','Changes the glass emission strength.','창문이 스스로 내는 빛의 세기를 바꿉니다.'),
 'seed':('Variation seed','변형 시드','Same settings and seed reproduce the same result.','같은 설정과 시드로 같은 결과를 재현합니다.'),
 'mode':('Editing mode','편집 모드','Automatic rebuilds slots; Manual and Exact preserve explicit layout.','자동은 배치를 다시 계산합니다. 수동·정확 지정은 명시된 배치를 유지합니다.'),
}
GROUPS={
 'BUILDING':(('Size','건물 크기',('floors','floor_height','width','depth')),
             ('Shape','형태',('site_orientation','massing_taper','massing_offset','balcony'))),
 'OPENINGS':(('Windows','창문',('bays','window_width','window_height','frame','mullions')),
             ('Entrance','출입문',('door_design','door_width','door_height','entrance_facade','entrance_bay','entrance_canopy')),
             ('Glass and frames','유리·창틀 색상',('glass_color','frame_color','glass_roughness','window_glow'))),
 'ROOF':(('Roof','지붕·난간',('slope','roof_parapet','roof_design')),
         ('Rooftop structures','옥상 구조물',('roof_access','roof_tank','roof_equipment','roof_screens','roof_walkway')),
         ('Connected equipment','설비·배관',('fixture_type','mep_radius','mep_support_spacing'))),
 'LANDSCAPE':(('Design','조경 구성',('vegetation_style','vegetation_layout','vegetation','vegetation_palette')),
              ('Size and spacing','크기·간격',('vegetation_scale','vegetation_variation','vegetation_spacing','vegetation_setback','vegetation_quality')),
              ('Painterly foliage','회화형 잎 표현',('vegetation_density','vegetation_wind','vegetation_planters'))),
 'SURFACE':(('Palette','색상·광택',('color','roof_color','wall_roughness','material_style')),
            ('Wall finish','외벽 표면',('wall_texture','texture_scale','texture_strength')),
            ('Surface wear','표면 노후',('aging_kind','aging'))),
 'FINISH':(('Lighting and variations','조명·변형',('energy','seed','mode')),)
}


def label(field,language='KO'):
    return CONTROLS.get(field,(field,field,'',''))[language=='KO']


def hint(field,language='KO'):
    return CONTROLS.get(field,(field,field,'',''))[2+(language=='KO')]


def search_fields(query):
    query=query.casefold().strip()
    return [field for field,words in CONTROLS.items() if query in field.casefold() or
            any(query in word.casefold() for word in words)]
