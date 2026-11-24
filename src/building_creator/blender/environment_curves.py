"""Copy-on-write native conductors, observed without changing their authority."""
from array import array
import math
import bpy
from building_creator.blender.resource_ownership import created
from building_creator.blender.observation import semantic_values,material_signature
from building_creator.blender.environment_lights import custom

def signature(data):
    return {'settings':semantic_values(data),'properties':custom(dict(data.items())),
            'splines':[{'settings':semantic_values(s),'points':[semantic_values(p) for p in s.points],'bezier':[semantic_values(p) for p in s.bezier_points]} for s in data.splines],
            'materials':[material_signature(m,{}) for m in data.materials],
            'bevel_object':data.bevel_object.as_pointer() if data.bevel_object else None,'taper_object':data.taper_object.as_pointer() if data.taper_object else None,
            'animated':bool(data.animation_data),'shape_keys':bool(data.shape_keys)}

def check_plan(g):
    if g.get('kind')!='ENV_CURVE' or g.get('curve_version')!='1.0.0' or g.get('segments')!=32 or len(g.get('points',[]))!=33:raise ValueError('지원하는 전선 Curve 계획/32분할이 아닙니다.')
    if type(g.get('radius')) not in (int,float) or not math.isfinite(g['radius']) or not 0<g['radius']<=.05:raise ValueError('전선 반경이 유효하지 않습니다.')
    if any(len(p)!=3 or any(type(v) not in (int,float) or not math.isfinite(v) for v in p) for p in g['points']):raise ValueError('전선 좌표가 유효하지 않습니다.')
    if any(math.dist(a,b)<=1e-8 for a,b in zip(g['points'],g['points'][1:])):raise ValueError('전선 Curve에 퇴화 구간이 있습니다.')
    if g.get('materials')!=['facility_dark']:raise ValueError('지원하는 전선 재질 역할이 아닙니다.')

def create(g,material):
    check_plan(g);data=created('curves',bpy.data.curves.new('Environment conductor','CURVE'))
    try:
        data['bc_environment_owned']=True;data.dimensions='3D';data.resolution_u=1;data.render_resolution_u=1;data.bevel_mode='ROUND';data.bevel_resolution=2;data.bevel_depth=g['radius'];data.fill_mode='FULL';data.use_fill_caps=True;data.use_path=False
        spline=data.splines.new('POLY');spline.points.add(32);spline.resolution_u=1;spline.use_cyclic_u=False
        spline.points.foreach_set('co',[x for p in g['points'] for x in (*p,1.)]);spline.points.foreach_set('radius',[1.]*33);spline.points.foreach_set('tilt',[0.]*33)
        data.materials.append(material('facility_dark'));return data
    except BaseException:
        if not data.users:bpy.data.curves.remove(data)
        raise

def verify(obj,g,materials):
    from mathutils import Matrix,Euler,Vector
    check_plan(g)
    if obj.type!='CURVE':raise ValueError('실제 전선 Curve 종류가 다릅니다: '+g.get('wire_id',''))
    data=obj.data;f=g.get('frame',{'origin':[0,0,0],'yaw':0});matrix=Matrix.Translation(Vector(f['origin']))@Euler((0,0,f['yaw']),'XYZ').to_matrix().to_4x4()
    if tuple(map(tuple,obj.matrix_world))!=tuple(map(tuple,matrix)) or obj.modifiers or obj.animation_data or data.animation_data or data.shape_keys:raise ValueError('실제 전선 변환·수정자·애니메이션을 먼저 보존하세요: '+g['wire_id'])
    if (data.dimensions!='3D' or data.resolution_u!=1 or data.render_resolution_u!=1 or data.bevel_mode!='ROUND' or data.bevel_resolution!=2 or data.bevel_depth!=array('f',[g['radius']])[0] or data.fill_mode!='FULL' or not data.use_fill_caps or data.extrude!=0 or data.offset!=0 or data.bevel_object or data.taper_object or data.use_path or data.bevel_factor_start!=0 or data.bevel_factor_end!=1 or len(data.splines)!=1):raise ValueError('실제 전선의 굵기·분할·단면 설정이 다릅니다: '+g['wire_id'])
    s=data.splines[0]
    if s.type!='POLY' or s.use_cyclic_u or s.resolution_u!=1 or len(s.points)!=33:raise ValueError('실제 전선이 32분할 열린 Curve가 아닙니다: '+g['wire_id'])
    actual=array('f',[0])*132;s.points.foreach_get('co',actual)
    if actual.tobytes()!=array('f',[x for p in g['points'] for x in (*p,1.)]).tobytes() or any(p.radius!=1 or p.tilt!=0 for p in s.points) or list(data.materials)!=list(materials):raise ValueError('실제 전선 좌표·반경·재질 참조가 계획과 다릅니다: '+g['wire_id'])
