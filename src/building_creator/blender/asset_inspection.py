"""Read-only copied Asset inspection, guarded immutable publication and overlay."""
import json,math
import bpy
from bpy.app.handlers import persistent
from building_creator.core.values import new_id,canonical_json
from building_creator.assets.spatial import inspect,template,transform,bounds,kind

_drafts={};_handler=None
FIELDS=('profile','semantic','anchors','ports','pole_channels','gate_left_group','gate_right_group','gate_slide_group','sign_rule','sign_speed','sign_arrow','clearances','minimum','maximum','include_materials','adapter_mode','adapter_position','adapter_rotation','adapter_scale')

def settings(scene):
    s=scene.bc_asset_inspection
    return tuple(tuple(getattr(s,k)) if k in ('minimum','maximum','adapter_position','adapter_rotation','adapter_scale') else getattr(s,k) for k in FIELDS)

def adapter(scene):
    from building_creator.core.values import Transform
    s=scene.bc_asset_inspection;obj=source(scene)
    if s.adapter_mode=='CUSTOM':
        from mathutils import Euler
        return Transform(tuple(s.adapter_position),tuple(Euler(s.adapter_rotation,'XYZ').to_quaternion()),tuple(s.adapter_scale),space='ASSET').to_dict()
    return Transform(rotation_quaternion=tuple(obj.matrix_local.to_quaternion()),scale=tuple(obj.scale),space='ASSET').to_dict()

def source(scene):
    obj=scene.bc_settings.asset_source
    if obj is None or obj.type!='MESH':raise ValueError('기존 메시 원본을 명시적으로 선택하세요. 활성 선택을 추측해서 사용하지 않습니다.')
    return obj

def clear(scene):
    global _handler
    _drafts.pop(scene.as_pointer(),None)
    if not _drafts and _handler is not None:bpy.types.SpaceView3D.draw_handler_remove(_handler,'WINDOW');_handler=None
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type=='VIEW_3D':area.tag_redraw()

def defaults(scene):
    from building_creator.blender.adapters.asset_sources import geometry_from_source
    obj=source(scene);s=scene.bc_asset_inspection
    if any(json.loads(v) for v in (s.anchors,s.ports,s.clearances,s.pole_channels)) and not s.replace_template:raise ValueError('작성한 공간 입력을 보존합니다. 기본형으로 바꾸려면 명시적으로 선택하세요.')
    g=geometry_from_source({'source':{'kind':'OBJECT','datablock_name':obj.name}})
    t=adapter(scene)
    lo,hi=bounds([transform(t,p) for p in g['vertices']]);dimensions=[hi[i]-lo[i] for i in range(3)]
    raw_lo,raw_hi=bounds(g['vertices']);raw_dimensions=[raw_hi[i]-raw_lo[i] for i in range(3)]
    aid=new_id('ast');semantic='FIXTURE.CUSTOM' if s.profile=='PROP' else s.profile;v=template(aid,semantic,raw_dimensions)
    clear(scene);s.draft_id=aid;s.semantic=semantic;s.anchors=canonical_json(v['anchors']);s.ports=canonical_json(v['ports']);s.clearances=canonical_json(v['clearance'])
    if semantic in ('LIVING.POLE_KR','LIVING.POLE_JP'):
        from building_creator.assets.utility_poles import CHANNELS
        s.pole_channels=canonical_json({channel:port['port_id'] for channel,port in zip(CHANNELS,v['ports'])})
    else:s.pole_channels='{}'
    # Explicit proposed limits bracket the measured native dimensions. The
    # displayed interval avoids promising exact decimal equality after RNA's
    # float32 transport; existing candidate tolerances remain unchanged.
    s.minimum=[max(0,math.floor(v*10000-1)/10000) for v in dimensions];s.maximum=[math.ceil(v*10000+1)/10000 for v in dimensions];s.acknowledged=False;s.replace_template=False
    s.message='측정 치수로 시작값 작성 · 실제 포트 접점·방향은 미리보기에서 직접 확인하세요. 원본은 변경하지 않았습니다.'

def capture(scene,aid):
    from building_creator.blender.adapters.assets import prepare_asset
    s=scene.bc_asset_inspection
    compat={k:[] for k in ('building_types','architectural_styles','regions','eras','hosts','render_styles','required_capabilities')}
    compat['size_range']={'min':list(s.minimum),'max':list(s.maximum)}
    asset=prepare_asset(source(scene),s.semantic,anchors=json.loads(s.anchors),ports=json.loads(s.ports),clearances=json.loads(s.clearances),compatibility=compat,include_materials=s.include_materials,_new_asset_id=aid)
    from building_creator.assets.catalog import Asset
    d=asset.to_dict();d['adapter_transform']=adapter(scene)
    from building_creator.assets.spatial import KEY,VERSION
    d['extensions'][KEY]={'version':VERSION,'profile':kind(s.profile) or 'PROP'}
    if s.semantic in ('LIVING.POLE_KR','LIVING.POLE_JP'):
        from building_creator.assets.pole_contract import KEY as POLE_KEY,VERSION as POLE_VERSION
        d['extensions'][POLE_KEY]={'version':POLE_VERSION,'rule':s.semantic[-2:],'ports':json.loads(s.pole_channels)}
    if s.semantic.startswith('LIVING.SIGN_'):
        from building_creator.assets.sign_contract import KEY as SIGN_KEY,VERSION as SIGN_VERSION
        d['extensions'][SIGN_KEY]={'version':SIGN_VERSION,'rule':s.sign_rule,'speed':s.sign_speed if s.semantic=='LIVING.SIGN_SPEED' else None,'arrow':s.sign_arrow if s.semantic=='LIVING.SIGN_DIRECTION' else None}
    if s.semantic in ('BOUNDARY.SWING','BOUNDARY.SLIDE'):
        from building_creator.core.gate_asset_motion import KEY as GATE_KEY,VERSION as GATE_VERSION
        obj=source(scene);mesh=d['extensions']['org.buildingcreator.geometry'];native=obj.data
        if len(mesh['vertices'])!=len(native.vertices) or len(mesh['faces'])!=len(native.polygons) or any(list(face.vertices)!=saved for face,saved in zip(native.polygons,mesh['faces'])):
            raise ValueError('평가된 메시의 정점·면 순서가 원본과 달라 대문 그룹을 추측하지 않습니다. 수정자를 적용한 별도 복사본을 선택하세요.')
        if any(math.dist(v.co,point)>1e-6 for v,point in zip(native.vertices,mesh['vertices'])):
            raise ValueError('평가된 메시의 정점 위치가 원본과 다릅니다. 대문 그룹을 추측하지 않습니다.')
        names={'LEFT':s.gate_left_group,'RIGHT':s.gate_right_group} if s.semantic=='BOUNDARY.SWING' else {'SLIDE':s.gate_slide_group}
        if any(not name or obj.vertex_groups.get(name) is None for name in names.values()) or len(set(names.values()))!=len(names):raise ValueError('각 대문 문짝의 서로 다른 실제 정점 그룹을 명시적으로 선택하세요.')
        indices={key:obj.vertex_groups[name].index for key,name in names.items()};groups=[]
        for vertex in native.vertices:
            weights={item.group:item.weight for item in vertex.groups};present=[key for key,index in indices.items() if index in weights and weights[index]>0]
            if len(present)!=1 or abs(weights[indices[present[0]]]-1)>1e-6:raise ValueError('각 정점은 선택한 문짝 그룹 하나에 가중치 1로 속해야 합니다: '+str(vertex.index))
            groups.append(present[0])
        d['extensions'][GATE_KEY]={'version':GATE_VERSION,'groups':groups}
    return Asset.from_dict(d)

def preview(scene):
    global _handler
    clear(scene);s=scene.bc_asset_inspection;obj=source(scene)
    if not s.draft_id:s.draft_id=new_id('ast')
    asset=capture(scene,s.draft_id);report=inspect(asset.to_dict())
    if asset.to_dict()['semantic'] in ('LIVING.POLE_KR','LIVING.POLE_JP'):
        from building_creator.assets.pole_contract import resolve as pole_ports
        try:pole_ports(asset.to_dict(),report['ports'])
        except ValueError as exc:report['reasons'].append(str(exc))
    if asset.to_dict()['semantic'].startswith('LIVING.SIGN_'):
        from building_creator.assets.sign_contract import validate as sign_art
        try:sign_art(asset.to_dict(),report['ports'])
        except ValueError as exc:report['reasons'].append(str(exc))
    if asset.to_dict()['semantic'] in ('BOUNDARY.SWING','BOUNDARY.SLIDE'):
        from building_creator.core.gate_asset_motion import sweep
        from building_creator.application.commands.village_assets import record
        data=asset.to_dict();geometry=data['extensions']['org.buildingcreator.geometry']
        try:
            copied=record(data,geometry);width=report['dimensions'][0]
            sweep(copied,width,data['semantic'].split('.')[-1],1);sweep(copied,width,data['semantic'].split('.')[-1],-1)
        except (ValueError,KeyError,TypeError) as exc:report['reasons'].append(str(exc))
    p={'asset':asset,'report':report,'settings':settings(scene),'source':obj,'source_pointer':obj.as_pointer(),'matrix':tuple(map(tuple,obj.matrix_world)),'origin':tuple(obj.matrix_world.translation)}
    # Construct only GPU batches, never native scene IDs or authoritative data.
    if not bpy.app.background:
        import gpu
        from gpu_extras.batch import batch_for_shader
        shader=gpu.shader.from_builtin('UNIFORM_COLOR');p['shader']=shader
        p['batches']=[(color,batch_for_shader(shader,'LINES',{'pos':lines})) for color,lines in lines(report,p['origin']) if lines]
        if _handler is None:_handler=bpy.types.SpaceView3D.draw_handler_add(draw,(),'WINDOW','POST_VIEW')
    _drafts[scene.as_pointer()]=p;s.acknowledged=False;s.message='공간 계약 차단 · '+' / '.join(report['reasons']) if report['reasons'] else '공간 계약 미리보기 · 축/포트/여유와 치수를 확인한 후 명시적으로 등록하세요.'
    return p

def validate(scene,p):
    obj=source(scene)
    if settings(scene)!=p['settings'] or obj.as_pointer()!=p['source_pointer'] or tuple(map(tuple,obj.matrix_world))!=p['matrix']:raise ValueError('미리보기 이후 원본·입력이 달라졌습니다. 다시 검사하세요.')
    if capture(scene,p['asset'].to_dict()['asset_id'])!=p['asset']:raise ValueError('미리보기 이후 원본 메시·재질·UV·이미지 등이 달라졌습니다. 다시 검사하세요.')
    if p['report']['reasons']:raise ValueError('부적합한 공간 계약은 등록 후보로 확정할 수 없습니다: '+' / '.join(p['report']['reasons']))

def register_asset(scene):
    from building_creator.blender.adapters.assets import publish_asset
    s=scene.bc_asset_inspection;p=_drafts.get(scene.as_pointer())
    if p is None or not s.acknowledged:raise ValueError('공간 미리보기와 방향·치수·포트·여유 확인이 필요합니다.')
    validate(scene,p);before={t.as_pointer() for t in bpy.data.texts};old_choice=scene.bc_settings.asset_choice
    try:
        asset=publish_asset(p['asset'],source(scene),thumbnail=True)
        d=asset.to_dict();scene.bc_settings.asset_choice=d['asset_id']+'@'+d['version']
    except BaseException:
        # Remove only this attempted publication; unrelated registry records
        # and user source data are never part of rollback cleanup.
        for t in list(bpy.data.texts):
            if t.as_pointer() not in before and t.get('bc_role')=='asset' and t.get('bc_asset_id')==p['asset'].to_dict()['asset_id']:bpy.data.texts.remove(t)
        scene.bc_settings.asset_choice=old_choice
        raise
    clear(scene);s.draft_id='';s.acknowledged=False;s.message='검사한 ID·메시·재질과 공간 계약을 독립 에셋으로 등록했습니다.'
    return asset

def lines(report,origin):
    """Drawing values only; same Asset transforms used by the inspection."""
    def world(p):return [p[i]+origin[i] for i in range(3)]
    def box(lo,hi,t=None):
        pts=[[x,y,z] for x in (lo[0],hi[0]) for y in (lo[1],hi[1]) for z in (lo[2],hi[2])]
        pts=[world(transform(t,p) if t else p) for p in pts]
        return [pts[j] for i in range(8) for bit in (1,2,4) if i<(i^bit) for j in (i,i^bit)]
    groups=[];size=max(report['dimensions'] or [1]);length=max(.5,min(3,size*.4));mark=max(.06,length*.15)
    if report['bounds']:groups.append(((.8,.8,.8,1),box(*report['bounds'])))
    for axis,color in enumerate(((1,.15,.15,1),(.15,1,.15,1),(.15,.4,1,1))):
        v=[0,0,0];v[axis]=length;groups.append((color,[world([0,0,0]),world(v)]))
    groups.append(((1,1,.1,1),[world([0,0,0]),world([0,-length,0])]))
    anchors=[]
    for a in report['anchors']:
        p=a['transform']['position']
        for k in range(3):
            lo=list(p);hi=list(p);lo[k]-=mark;hi[k]+=mark;anchors.extend((world(lo),world(hi)))
    groups.append(((0,1,1,1),anchors));ports=[]
    for p in report['ports']:
        at=p['transform']['position'];direction=p['direction'];norm=math_length(direction)
        ports.extend((world(at),world([at[i]+length*.5*direction[i]/norm for i in range(3)])))
        for k in range(3):
            a=list(at);b=list(at);a[k]-=mark;b[k]+=mark;ports.extend((world(a),world(b)))
    groups.append(((1,.1,1,1),ports));clearances=[]
    for c in report['clearance']:
        half=[v/2 for v in c['dimensions']];clearances.extend(box([-v for v in half],half,c['transform']))
    groups.append(((1,.55,.1,1),clearances));return groups

def math_length(v):return sum(x*x for x in v)**.5

def draw():
    p=_drafts.get(bpy.context.scene.as_pointer())
    if not p or 'batches' not in p:return
    import gpu
    before=(gpu.state.blend_get(),gpu.state.depth_test_get(),gpu.state.line_width_get())
    try:
        gpu.state.blend_set('ALPHA');gpu.state.depth_test_set('NONE');gpu.state.line_width_set(2)
        for color,batch in p['batches']:p['shader'].bind();p['shader'].uniform_float('color',color);batch.draw(p['shader'])
    finally:gpu.state.blend_set(before[0]);gpu.state.depth_test_set(before[1]);gpu.state.line_width_set(before[2])

@persistent
def clear_all(*_):
    global _handler
    _drafts.clear()
    if _handler is not None:bpy.types.SpaceView3D.draw_handler_remove(_handler,'WINDOW');_handler=None

def register():
    for name in ('load_pre','undo_pre','redo_pre'):
        hooks=getattr(bpy.app.handlers,name)
        if clear_all not in hooks:hooks.append(clear_all)

def unregister():
    clear_all()
    for name in ('load_pre','undo_pre','redo_pre'):
        hooks=getattr(bpy.app.handlers,name)
        if clear_all in hooks:hooks.remove(clear_all)
