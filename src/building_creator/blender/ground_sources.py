"""Read-only surface capture and explicitly owned material copies at the boundary."""
from copy import deepcopy
import math
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from building_creator.core.values import digest,new_id
from building_creator.blender.adapters.execution import material_fingerprint

ATTRIBUTE_FIELDS={'FLOAT':'value','INT':'value','INT8':'value','BOOLEAN':'value',
                  'FLOAT_VECTOR':'vector','FLOAT2':'vector','FLOAT_COLOR':'color','BYTE_COLOR':'color'}


def mesh_snapshot(scene,obj,offset=(0,0,0),*,include_layers=False,query_vertices=None):
    if obj is None or obj.type!='MESH' or obj.name not in scene.objects:raise ValueError('지정한 지면 참조가 끊어졌습니다.')
    if obj.mode!='OBJECT':raise ValueError('지면 편집 모드를 종료한 뒤 복사 또는 연결하세요.')
    evaluated=obj.evaluated_get(scene.view_layers[0].depsgraph);mesh=evaluated.to_mesh(preserve_all_data_layers=True,depsgraph=scene.view_layers[0].depsgraph)
    try:
        mesh.calc_loop_triangles();matrix=evaluated.matrix_world;flip=matrix.determinant()<0
        order=lambda seq:list(reversed(seq)) if flip else list(seq)
        vertices=[[v+offset[i] for i,v in enumerate(matrix@p.co)] for p in mesh.vertices]
        if query_vertices is not None:
            # Keep the legacy snapshot/evidence bytes above unchanged. Query
            # the same actual local RNA coordinates and matrix values without
            # rounding the intermediate world position to float32 at6km.
            m=tuple(map(tuple,matrix))
            query_vertices.extend([[sum(m[i][j]*p.co[j] for j in range(3))+m[i][3]+offset[i] for i in range(3)] for p in mesh.vertices])
        g={'vertices':vertices,'edges':[list(e.vertices) for e in mesh.edges],
           'faces':[order(p.vertices) for p in mesh.polygons],'triangles':[order(t.vertices) for t in mesh.loop_triangles],
           'face_materials':[p.material_index for p in mesh.polygons],'smooth_faces':[p.use_smooth for p in mesh.polygons],
           'uv_maps':{layer.name:[[list(layer.data[i].uv) for i in order(p.loop_indices)] for p in mesh.polygons] for layer in mesh.uv_layers},'attributes':[]}
        for attribute in mesh.attributes:
            if attribute.name.startswith('.') or attribute.name in ('position','material_index','sharp_face') or attribute.name in g['uv_maps']:continue
            if attribute.name=='custom_normal' and attribute.data_type=='INT16_2D' and attribute.domain=='CORNER' and mesh.has_custom_normals:continue
            field=ATTRIBUTE_FIELDS.get(attribute.data_type)
            if not field:raise ValueError('복사할 수 없는 지면 속성 형식입니다: '+attribute.name+' / '+attribute.data_type)
            values=[]
            for item in attribute.data:
                v=getattr(item,field);values.append(v if isinstance(v,(int,float,bool)) else list(v))
            if flip and attribute.domain=='CORNER':values=[values[i] for p in mesh.polygons for i in reversed(p.loop_indices)]
            g['attributes'].append({'name':attribute.name,'type':attribute.data_type,'domain':attribute.domain,'field':field,'values':values})
        if mesh.has_custom_normals:
            normal=matrix.to_3x3().inverted().transposed()
            g['corner_normals']=[[list((normal@mesh.corner_normals[i].vector).normalized()) for i in order(p.loop_indices)] for p in mesh.polygons]
        if include_layers:
            from building_creator.blender.mesh_layers import snapshot
            g.update(snapshot(mesh,flip))
        from building_creator.core.ground_surface import validate_mesh
        validate_mesh(g)
        return g,[m.original if m else None for m in mesh.materials]
    finally:evaluated.to_mesh_clear()


def material_evidence(material):
    if material is None:return None
    from building_creator.blender.observation import material_signature
    return material_signature(material,{})


def source_evidence(scene,obj,*,include_resources=False):
    mesh,materials=mesh_snapshot(scene,obj,include_layers=include_resources)
    if include_resources:
        from building_creator.blender.material_resources import capture
        return digest([mesh,[capture(m,explicit=True) if m else None for m in materials],[list(r) for r in obj.matrix_world],obj.hide_render,obj.hide_viewport])
    return digest([mesh,[material_evidence(m) for m in materials],[list(r) for r in obj.matrix_world],obj.hide_render,obj.hide_viewport])


def validate_materials(materials):
    visited=set()
    def tree(value,depth=0):
        if value is None or value.as_pointer() in visited:return
        if depth>16:raise ValueError('재질 노드 그룹의 복사 깊이를 초과했습니다.')
        visited.add(value.as_pointer())
        if value.animation_data:raise ValueError('애니메이션·드라이버 재질은 정적 복사 전에 명시적으로 베이크하세요.')
        for n in value.nodes:
            group=getattr(n,'node_tree',None)
            if group:tree(group,depth+1)
            image=getattr(n,'image',None)
            if image:
                len(image.pixels)  # Resolve a lazy file image before copying; missing bytes are an error.
                if not image.has_data:raise ValueError('원본 재질 이미지의 실제 픽셀을 읽을 수 없습니다. 원본 파일을 먼저 복구하세요.')
            if image and (image.source not in ('FILE','GENERATED') or image.size[0]*image.size[1]*4*4>256*1024**2):
                raise ValueError('정적 복사는 단일 이미지 256MiB 이하의 FILE/GENERATED 이미지만 지원합니다.')
    for m in materials:
        if m:
            if m.animation_data:raise ValueError('애니메이션 재질은 정적 복사 전에 베이크하세요.')
            tree(m.node_tree)


def clone_material(source):
    from building_creator.blender.resource_ownership import created
    if source is None:return None
    validate_materials([source]);groups={};images={}
    def tree(value):
        for n in value.nodes:
            group=getattr(n,'node_tree',None)
            if group:
                key=group.as_pointer()
                if key not in groups:groups[key]=created('node_groups',group.copy());groups[key].use_fake_user=False;tree(groups[key])
                n.node_tree=groups[key]
            original=getattr(n,'image',None)
            if original:
                key=original.as_pointer()
                if key not in images:
                    from building_creator.blender.material_resources import clone_image
                    images[key]=clone_image(original)
                n.image=images[key]
    result=created('materials',source.copy());result.use_fake_user=False;result['bc_ground_copy']=True
    for key in ('bc_material_key','bc_material_fingerprint'):result.pop(key,None)
    if result.node_tree:tree(result.node_tree)
    return result


def selected_target(scene,environment,obj,bindings=None,city=None):
    """Return a proposal and a stable target ID; never stamp the source object."""
    from building_creator.application.commands.ground import upgrade_ground
    from building_creator.blender.adapters.city import load_city
    from building_creator.core.city import CityDocument
    from building_creator.blender.adapters.environment import load_environment_plan
    if obj is None or obj.type!='MESH' or obj.name not in scene.objects:raise ValueError('연결할 기존 지면을 명시적으로 지정하세요.')
    env,city=upgrade_ground(environment,city or load_city(scene) or CityDocument())
    bound=dict(scene.get('bc_external_grounds',{}).items());bound.update(bindings or {})
    for gid,g in env.data['grounds'].items():
        if g['kind']=='EXTERNAL' and bound.get(g['object_id'])==obj:return env,city,gid,{}
    if obj.get('bc_environment_id'):
        if obj.get('bc_environment_id')!=env.building_id:raise ValueError('다른 환경 문서의 지면입니다.')
        plan=load_environment_plan(scene);entry=plan.by_id.get(obj.get('bc_environment_component')) if plan else None
        gid=entry.geometry_value('ground_id') if entry else None
        if not gid and entry and entry.component['semantic'].startswith('terrain:'):gid=entry.component['semantic'].split(':')[1]
        if gid not in env.data['grounds'] or env.data['grounds'][gid]['kind'] not in ('TERRAIN','MESH'):raise ValueError('실제 지면 메시를 선택하세요. 식생·도로·대지는 연결 대상이 아닙니다.')
        return env,city,gid,{}
    from building_creator.blender.ground import candidates
    if not any(v['object']==obj for v in candidates(scene)):raise ValueError('지정한 오브젝트는 연결 가능한 지면이 아닙니다.')
    mesh,_=mesh_snapshot(scene,obj);gid,key=new_id('gnd'),new_id('groundref')
    fid=next((f for f,v in env.data['frames'].items() if v['owner_id']==env.building_id and v['origin']==[0,0,0] and v['yaw']==0),None)
    def add(d):
        nonlocal fid
        if fid is None:fid=new_id('frame');d['frames'][fid]={'origin':[0,0,0],'yaw':0,'owner_id':env.building_id}
        from building_creator.core.environment import bounds_of
        d['grounds'][gid]={'kind':'EXTERNAL','object_id':key,'bounds':list(bounds_of(mesh['vertices'])),
            'owner_id':env.building_id,'frame_id':fid,'extensions':{}}
    return env.edited(add),city,gid,{key:obj}


def target_objects(scene,document,gid,bindings=None,plan=None,*,ctx=None):
    ground=document.data['grounds'][gid]
    if ground['kind']=='EXTERNAL':
        bound=dict(scene.get('bc_external_grounds',{}).items());bound.update(bindings or {})
        obj=bound.get(ground['object_id'])
        if obj is None or obj.type!='MESH' or obj.name not in scene.objects:raise ValueError('기존 지면 참조가 끊어졌습니다. 새 바닥으로 대체하지 않습니다.')
        return [obj]
    if ground['kind'] not in ('MESH','TERRAIN'):raise ValueError('지원하지 않는 연결 대상입니다.')
    if ctx is not None:
        ids=ctx.ground_component_ids(gid)
        by_cid=ctx.objects_by_cid
        result=[o for cid in ids for o in by_cid.get(cid,())]
        if not result:raise ValueError('기존 지면의 실제 메시가 없습니다.')
        return result
    from building_creator.blender.adapters.environment import load_environment_plan
    plan=plan or load_environment_plan(scene)
    ids={e.component_id for e in plan.components if e.component['semantic'].startswith('terrain:'+gid+':') or ('"ground_id":' in e.canonical_payload and e.geometry_value('ground_id')==gid)} if plan else set()
    result=[o for o in scene.objects if o.get('bc_environment_id')==document.building_id and o.get('bc_environment_component') in ids]
    if not result:raise ValueError('기존 지면의 실제 메시가 없습니다.')
    return result


def surface(scene,document,gid,bindings=None,plan=None,accepted=None,*,ctx=None):
    if ctx is not None and gid in ctx.ground_surfaces:
        return ctx.ground_surfaces[gid]
    is_external=document.data['grounds'][gid]['kind']=='EXTERNAL'
    objects=target_objects(scene,document,gid,bindings,plan,ctx=ctx);vertices=[];triangles=[];evidence=[]
    for obj in sorted(objects,key=lambda o:o.get('bc_environment_component','')):
        if not is_external:
            from building_creator.blender.adapters.environment import facts
            actual=digest(facts(obj))
            if actual!=obj.get('bc_environment_realized') and (accepted or {}).get(obj.get('bc_environment_component'))!=actual:
                raise ValueError('기존 지면의 실제 편집을 먼저 보존하거나 명시적으로 수락하세요.')
        query_vertices=[];mesh,materials=mesh_snapshot(scene,obj,query_vertices=query_vertices);offset=len(vertices);vertices.extend(query_vertices);triangles.extend([[i+offset for i in t] for t in mesh['triangles']])
        if is_external:
            evidence.append([obj.get('bc_environment_component'),digest(mesh),[material_evidence(m) for m in materials]])
    sample=value_surface(vertices,triangles)
    if not is_external:
        from building_creator.core.ground_surface import definition
        result=(sample,definition(document,gid))
    else:
        result=(sample,digest(evidence))
    if ctx is not None:ctx.ground_surfaces[gid]=result
    return result


def value_surface(vertices,triangles):
    # Work near the observed surface. Casting global6500m positions to native
    # BVH vectors or subtracting tiny polygon fragments there loses real local
    # detail. Thresholds and complete projected coverage remain unchanged.
    from building_creator.core.ground_projection import GroundProjection
    projection=GroundProjection(vertices,triangles)
    origin,vertices=projection.origin,projection.vertices
    triangle_normals=projection.normals
    extent_span=max(
        max(v[0] for v in vertices)-min(v[0] for v in vertices),
        max(v[1] for v in vertices)-min(v[1] for v in vertices),
    ) if vertices else 0.0
    query_pad=max(1e-6,1e-6*extent_span)
    tree=BVHTree.FromPolygons(vertices,triangles,all_triangles=True);top=max(v[2] for v in vertices)+1;length=top-min(v[2] for v in vertices)+2
    def sample(x,y):
        x-=origin[0];y-=origin[1]
        p,n,_,_=tree.ray_cast(Vector((x,y,top)),Vector((0,0,-1)),length)
        if p is None or n.z<.25:
            # BVH may choose the vertical skirt, or miss a shared outer edge.
            # Resolve that edge from the same observed triangles, never a floor.
            from building_creator.core.ground_surface import barycentric
            hits=[]
            ids=set(projection.wide)
            for key in projection.cells((x-query_pad,y-query_pad,x+query_pad,y+query_pad)):
                ids.update(projection.buckets.get(key,()))
            for i in ids:
                tri,nz=triangle_normals[i]
                weights=barycentric(x,y,*tri)
                if weights is not None:hits.append((sum(v[2]*w for v,w in zip(tri,weights)),nz))
            if hits:
                valid_z=[z for z,nz in hits if nz>=.25]
                if valid_z:
                    height=max(valid_z)
                    if max(z for z,_ in hits)-height<1e-4:return height+origin[2]
            # Narrow road/miter cut triangles can shift by 1-2 float32 ULPs (~8e-6m at 64m),
            # exceeding dimensionless 1e-7 barycentric tolerance while physically on the edge.
            from building_creator.core.environment import polygon_distance
            f32_ulp=max(1e-6,2.**(math.frexp(max(1.,extent_span))[1]-23))
            f32_pad=max(1e-5,3.*f32_ulp)
            near_hits=[]
            for key in projection.cells((x-f32_pad,y-f32_pad,x+f32_pad,x+f32_pad)):
                ids.update(projection.buckets.get(key,()))
            for i in ids:
                tri,nz=triangle_normals[i]
                if nz<.25:continue
                dist=max(0.,polygon_distance(x,y,[p[:2] for p in tri]))
                if dist<=f32_pad:
                    a,b,c=tri
                    den=(b[1]-c[1])*(a[0]-c[0])+(c[0]-b[0])*(a[1]-c[1])
                    if abs(den)>=1e-12:
                        u=min(1.,max(0.,((b[1]-c[1])*(x-c[0])+(c[0]-b[0])*(y-c[1]))/den))
                        v=min(1.-u,max(0.,((c[1]-a[1])*(x-c[0])+(a[0]-c[0])*(y-c[1]))/den))
                        near_hits.append((dist,a[2]*u+b[2]*v+c[2]*(1.-u-v)))
            if near_hits:
                best_d=min(d for d,_ in near_hits)
                return max(z for d,z in near_hits if d<=best_d+1e-7)+origin[2]
            raise ValueError('지정한 지면의 범위 밖·빈 공간·급경사입니다.')
        return p.z+origin[2]
    sample.projection=projection
    sample.covered=projection.covered
    sample.contact_points=projection.contact_points
    sample.support_triangles=projection.support_triangles
    return sample


def linked_reference_surface(document,gid):
    """Read the original generated ground beneath an unchanged linked access.

    Authored access points describe the walking surface, while their terrain
    support can lie below it. Reuse the canonical generator and archived ground
    template instead of treating a surface point as a new ground elevation.
    This transient reference is never published, and changes no document/plan.
    """
    from copy import deepcopy
    from building_creator.core.environment import EnvironmentDocument
    from building_creator.core.frames import point
    from building_creator.generators.environment import EnvironmentGenerator
    from building_creator.application.services.road_proposal import mesh_values
    ground=document.data['grounds'][gid];frame=document.data['frames'][ground['frame_id']]
    local=EnvironmentGenerator.local_document(document,ground['frame_id']).to_dict()
    for key,value in list(local['grounds'].items()):
        if value['kind']=='LINK':local['grounds'][key]=deepcopy(value['template'])
    # Scatter is not needed to identify the original supporting triangles.
    local['vegetation']={}
    reference=EnvironmentDocument(local,local=True)
    reference_plan=EnvironmentGenerator().generate(reference)
    vertices,triangles=mesh_values(reference,reference_plan,gid)
    return value_surface([point(frame,p) for p in vertices],triangles)


def validate_links(scene,document,bindings=None,plan=None,accepted=None,proposed=None,*,ctx=None):
    from building_creator.core.frames import point
    from building_creator.core.environment import polygon_distance,road_strips
    cache={}
    for gid,g in document.data['grounds'].items():
        if g['kind'] not in ('LINK','MESH') and not g.get('applications') and gid not in (proposed or {}):continue
        if (g['kind']=='MESH' and not g.get('applications') and not document.data['vegetation'].get(gid,{}).get('frozen_points')
                and not any(v['ground_id']==gid for category in ('sites','roads') for v in document.data[category].values())):continue
        target=g['target_ground_id'] if g['kind']=='LINK' else gid
        if target not in cache:cache[target]=(proposed or {}).get(target) or surface(scene,document,target,bindings,plan,accepted,ctx=ctx)
        sample,evidence=cache[target]
        if g['kind']=='LINK' and evidence!=g['surface_evidence']:raise ValueError('지정한 지면이 미리보기 이후 변경되었습니다. 연결을 다시 확인하세요.')
        frame=document.data['frames'][g['frame_id']];x0,y0,x1,y1=g['bounds']
        application=document.data['grounds'].get(g.get('application_target'),{}).get('applications',{}).get(gid)
        access_reference=None
        def expected(x,y,default):
            if application is None:return default
            from building_creator.generators.terrain_application import samplers
            from building_creator.core.values import canonical_json
            local=point(frame,[x,y,0],inverse=True)
            for bounds,ref in samplers(canonical_json(application)):
                if bounds[0]-1e-8<=local[0]<=bounds[2]+1e-8 and bounds[1]-1e-8<=local[1]<=bounds[3]+1e-8:return ref(*local[:2])+frame['origin'][2]
            raise ValueError('보호 대상이 원본 마을 지형 범위를 벗어납니다.')
        def expected_access(x,y,default):
            nonlocal access_reference
            if application is not None or g['kind']!='LINK':return expected(x,y,default)
            if access_reference is None:access_reference=linked_reference_surface(document,gid)
            return access_reference(x,y)
        if g['kind']=='LINK':sample.covered([point(frame,[x,y,0])[:2] for x,y in ((x0,y0),(x1,y0),(x1,y1),(x0,y1))])
        nx=max(1,math.ceil((x1-x0)/2));ny=max(1,math.ceil((y1-y0)/2))
        if g['kind']=='LINK':
            for i in range(nx+1):
                for j in range(ny+1):
                    x,y,_=point(frame,[x0+(x1-x0)*i/nx,y0+(y1-y0)*j/ny,0]);z=sample(x,y)
                    if application and abs(z-expected(x,y,z))>.025:raise ValueError('대상 메시 해상도로 마을 지형·경계 높이를 보존할 수 없습니다. 적용 전 복사본을 명시적으로 세분화하세요.')
        for s in document.data['sites'].values():
            if s['ground_id']!=gid:continue
            poly=[point(frame,[*p[:2],s['height']]) for p in s['polygon']]
            for x,y in sample.contact_points(poly):
                if abs(sample(x,y)-expected(x,y,s['height']+frame['origin'][2]))>.011:raise ValueError('기존 지면의 돌출·경계가 보호된 대지 높이와 맞지 않습니다.')
            access=[point(frame,p) for p in s.get('access',[])]
            for a,b in zip(access,access[1:]):
                dx,dy=b[0]-a[0],b[1]-a[1];length2=dx*dx+dy*dy
                if not length2:continue
                for x,y in sample.contact_points([a,b]):
                    t=max(0,min(1,((x-a[0])*dx+(y-a[1])*dy)/length2))
                    if abs(sample(x,y)-expected_access(x,y,a[2]+t*(b[2]-a[2])))>.011:raise ValueError('기존 지면이 보호된 진입로 높이와 맞지 않습니다.')
            from building_creator.core.environment import bounds_of
            a,b,c,d=bounds_of(s['polygon'])
            points=[(p,False) for p in s['polygon']]+[(p,True) for p in s.get('access',[])]
            for i in range(math.ceil((c-a)/1)+1):
                for j in range(math.ceil((d-b)/1)+1):
                    p=[min(c,a+i),min(d,b+j)]
                    if polygon_distance(*p,s['polygon'])<=1e-7:points.append((p,False))
            for p,is_access in points:
                q=point(frame,[*p[:2],p[2] if len(p)>2 else s['height']])
                required=(expected_access if is_access else expected)(*q[:2],q[2])
                if abs(sample(*q[:2])-required)>.011:raise ValueError('기존 지면이 보호된 대지·진입로 높이와 맞지 않습니다. 자동 평탄화·건물 이동은 하지 않습니다.')
        from building_creator.core.road_junctions import project
        for r in project(document.data).values():
            if r['ground_id']!=gid:continue
            if r.get('surface_version',1)>=3:
                from building_creator.core.roads import bands,support
                for quad in bands(r):
                    for ids in ((0,1,2),(0,2,3)):
                        strip=[point(frame,quad[i]) for i in ids];sample.covered(strip)
                        for x,y in sample.contact_points(strip):
                            local=point(frame,[x,y,0],inverse=True);_,z=support(r,*local[:2]);level=z+frame['origin'][2]-.06
                            if abs(sample(x,y)-expected(x,y,level))>.011:raise ValueError('기존 지면이 편집한 도로·보도의 실제 삼각형 높이와 맞지 않습니다.')
                continue
            for a,b in zip(r['points'],r['points'][1:]):
                steps=max(1,math.ceil(math.dist(a[:2],b[:2])))
                half=r['width']/2+r.get('sidewalk',0);length=math.dist(a[:2],b[:2])
                nx,ny=-(b[1]-a[1])/length,(b[0]-a[0])/length
                strip=[point(frame,[x,y,0]) for x,y in next(iter(road_strips({**r,'points':[a,b]})))]
                world_a,world_b=point(frame,a),point(frame,b);dx,dy=world_b[0]-world_a[0],world_b[1]-world_a[1]
                for x,y in sample.contact_points(strip):
                    t=max(0,min(1,((x-world_a[0])*dx+(y-world_a[1])*dy)/(length*length)))
                    level=world_a[2]+t*(world_b[2]-world_a[2])-.06
                    if abs(sample(x,y)-expected(x,y,level))>.011:raise ValueError('기존 지면의 돌출·경계가 보호된 도로·보도 높이와 맞지 않습니다.')
                across=max(1,math.ceil(2*half))
                for i in range(steps+1):
                    p=[a[k]+(b[k]-a[k])*i/steps for k in range(3)]
                    for j in range(across+1):
                        lateral=-half+2*half*j/across;q=point(frame,[p[0]+nx*lateral,p[1]+ny*lateral,p[2]-.06])
                        if abs(sample(*q[:2])-expected(*q[:2],q[2]))>.011:raise ValueError('기존 지면이 보호된 도로·보도 높이와 맞지 않습니다.')
        veg=document.data['vegetation'].get(gid,{})
        if veg.get('frozen_points'):
            from building_creator.core.vegetation import metadata,protected
            entities=metadata(veg).get('entities',{})
            only_protected=g['kind']=='TERRAIN' and not g.get('applications')
            for rows in veg['frozen_points'].values():
                for row in rows:
                    if only_protected and not protected(entities.get(row[6],{}) if len(row)>6 else {}):continue
                    q=point(frame,row[:3])
                    if abs(sample(*q[:2])-q[2])>.025:raise ValueError('저장된 식생의 접지 높이가 다릅니다. 로컬 배치·종류·변형은 자동 변경하지 않습니다.')
    return cache
