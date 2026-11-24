"""Native realization of the existing copied mesh UV/attribute value contract."""
import bpy

from building_creator.blender.ground_sources import ATTRIBUTE_FIELDS


def snapshot(mesh, reflected=False):
    order=lambda seq:list(reversed(seq)) if reflected else list(seq)
    result={'uv_maps':{uv.name:[[list(uv.data[i].uv) for i in order(p.loop_indices)]
                              for p in mesh.polygons] for uv in mesh.uv_layers},
            'uv_active':mesh.uv_layers.active.name if mesh.uv_layers.active else None,
            'uv_render':next((uv.name for uv in mesh.uv_layers if uv.active_render),None),
            'edges':[list(e.vertices) for e in mesh.edges],'attributes':[]}
    for attr in mesh.attributes:
        if attr.name.startswith('.') or attr.name in ('position','material_index','sharp_face','bc_component_index') or attr.name in result['uv_maps']:continue
        # Blender 5.2 exposes its encoded split-normal storage as an attribute.
        # The evaluated, inverse-transformed corner_normals contract carries
        # these normals; copying the native encoding again would conflict with
        # normals_split_custom_set and is not a generic user attribute.
        if attr.name=='custom_normal' and attr.data_type=='INT16_2D' and attr.domain=='CORNER' and mesh.has_custom_normals:continue
        field=ATTRIBUTE_FIELDS.get(attr.data_type)
        if field is None or attr.domain not in ('POINT','EDGE','FACE','CORNER'):
            raise ValueError('Unsupported copied mesh attribute: '+attr.name+' / '+attr.data_type+' / '+attr.domain)
        values=[]
        for item in attr.data:
            value=getattr(item,field);values.append(value if isinstance(value,(bool,int,float)) else list(value))
        if reflected and attr.domain=='CORNER':values=[values[i] for p in mesh.polygons for i in reversed(p.loop_indices)]
        result['attributes'].append({'name':attr.name,'type':attr.data_type,'domain':attr.domain,'field':field,'values':values})
    return result


def apply(mesh, geometry):
    """Copy only validated values; never silently truncate layer topology."""
    from building_creator.validation.plans import validate_mesh_layers
    validate_mesh_layers(geometry)
    for name,faces in geometry.get('uv_maps',{}).items():
        uv=mesh.uv_layers.get(name) or mesh.uv_layers.new(name=name)
        if uv.name!=name:raise ValueError('Copied UV name collides with a native attribute: '+name)
        for face,values in zip(mesh.polygons,faces):
            for index,value in zip(face.loop_indices,values):uv.data[index].uv=value
    if geometry.get('uv_active') is not None:mesh.uv_layers.active=mesh.uv_layers[geometry['uv_active']]
    if geometry.get('uv_render') is not None:mesh.uv_layers[geometry['uv_render']].active_render=True
    edge_values={tuple(sorted(e.vertices)):e.index for e in mesh.edges}
    for item in geometry.get('attributes',[]):
        attr=mesh.attributes.get(item['name']) or mesh.attributes.new(item['name'],item['type'],item['domain'])
        if attr.name!=item['name'] or attr.data_type!=item['type'] or attr.domain!=item['domain'] or len(attr.data)!=len(item['values']):
            raise ValueError('Copied attribute topology or type differs: '+item['name'])
        values=item['values']
        if item['domain']=='EDGE':
            values=[None]*len(attr.data)
            for edge,value in zip(geometry['edges'],item['values']):values[edge_values[tuple(sorted(edge))]]=value
            if any(v is None for v in values):raise ValueError('Incomplete copied edge attribute: '+item['name'])
        for target,value in zip(attr.data,values):setattr(target,item['field'],value)
    mesh['bc_mesh_layers_contract']=1
