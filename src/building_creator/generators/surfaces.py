"""Versioned surface inputs and trim assignments, independent of Blender."""
import math

FINISHES=('SMOOTH','PLASTER','BRICK','CONCRETE','STONE','WOOD','TILE','IMAGE','TRIM')
# Horizontal strips, ordered from the bottom of the supplied image.
TRIM_ROLES={'wall':0,'frame':1,'structure':1,'roof':2,'slab':2,'door':3,
            'metal':4,'equipment':4,'tank':4,'paver':5,'planter':5,'planter_rim':5}
LIMITS={
    'material.texture_width':(.03,20.,.6),
    'material.texture_height':(.03,20.,.24),
    'material.texture_grout':(0.,.2,.012),
    'material.texture_contrast':(0.,1.,.65),
    'material.texture_relief':(0.,.1,.008),
    'material.texture_variation':(0.,1.,.22),
    'material.texture_rotation':(-180.,180.,0.),
    'material.texture_normal_strength':(0.,2.,1.),
    'material.toon_shadow':(.05,1.,.48),
    'material.trim_padding':(0.,.1,.004),
}
IMAGE_KEYS=tuple('material.texture_'+channel for channel in ('color_image','roughness_image','normal_image','height_image'))


def validate_surface(p):
    version=p.get('material.surface_version',1)
    if type(version) is not int or version not in (1,2):
        raise ValueError('Unsupported material.surface_version')
    if version==1:
        if p.get('material.wall_texture','SMOOTH') not in ('SMOOTH','PLASTER','BRICK'):
            raise ValueError('This finish requires surface version 2 / 새 재질 시스템을 선택하세요')
        return
    if p.get('material.wall_texture','SMOOTH') not in FINISHES:
        raise ValueError('Unknown wall finish')
    for key,(low,high,default) in LIMITS.items():
        value=p.get(key,default)
        if type(value) not in (int,float) or not math.isfinite(value) or not low<=value<=high:
            raise ValueError('Invalid surface setting: '+key)
    if p.get('material.texture_grout',.012)>=min(p.get('material.texture_width',.6),p.get('material.texture_height',.24))*.45:
        raise ValueError('Mortar must be narrower than the surface module / 줄눈이 무늬 크기보다 너무 큽니다')
    if type(p.get('material.toon_steps',3)) is not int or not 2<=p.get('material.toon_steps',3)<=8:
        raise ValueError('Toon steps must be 2–8')
    rows=p.get('material.trim_rows',6)
    if type(rows) is not int or not 1<=rows<=16 or p.get('material.trim_padding',.004)>=.45/rows:
        raise ValueError('Invalid trim rows or padding')
    if p.get('material.toon_lighting','ART') not in ('ART','SCENE'):
        raise ValueError('Unknown toon lighting')
    for key in IMAGE_KEYS:
        if not isinstance(p.get(key,''),str):
            raise ValueError('Image reference must be a path: '+key)
    if p.get('material.wall_texture') in ('IMAGE','TRIM') and not p.get(IMAGE_KEYS[0],'').strip():
        raise ValueError('Choose a color image for Image/Trim / 색상 이미지 파일을 선택하세요')


def trim_rows(geometry,appearance):
    """Per-face strip identity travels in the plan; object names are irrelevant."""
    if (geometry.get('kind')!='MESH' or appearance.get('material.surface_version',1)!=2 or
            appearance.get('material.wall_texture')!='TRIM' or appearance.get('material.override_all')):
        return None
    if 'surface_trim_rows' in geometry:
        return list(geometry['surface_trim_rows'])
    count=appearance.get('material.trim_rows',6)
    return [TRIM_ROLES.get(geometry['materials'][index],0)%count for index in geometry['face_materials']]
