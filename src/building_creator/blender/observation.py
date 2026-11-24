"""Versioned realization observations, independent of deterministic design hashes.

No cache survives a synchronous slice. Shared materials/node trees are read once
per slice; mesh buffers are always read, including edits without update tags.
"""
from array import array
import hashlib,json
import bpy
from pathlib import Path
from operator import attrgetter
from building_creator.core.values import digest

VERSION=3
_schemas={}
_presentation={'rna_type','name','is_active','show_expanded','persistent_uid'}
_node_presentation={'label','location','width','width_hidden','height','dimensions',
                    'select','show_options','show_preview','show_texture','use_custom_color','color'}


def semantic_values(value,*,assigned_runtime=False):
    """Observe writable settings, excluding editor layout and volatile timings."""
    node=isinstance(value,bpy.types.Node)
    selected=None
    if assigned_runtime:
        # Do not invoke unassigned optional getters merely to observe a Scene.
        # Assigned Python fields, including assignments equal to their default,
        # change this exact field tuple and are still read on every call.
        selected=tuple((p.identifier,getattr(p,'is_array',False)) for p in value.bl_rna.properties
            if p.identifier not in _presentation and (not node or p.identifier not in _node_presentation)
            and not p.is_readonly and p.type in ('BOOLEAN','INT','FLOAT','STRING','ENUM')
            and (not p.is_runtime or value.is_property_set(p.identifier)))
    key=(value.bl_rna.identifier,len(value.bl_rna.properties),node) if selected is None else (value.bl_rna.identifier,node,'ASSIGNED_RUNTIME',selected)
    if key not in _schemas:
        if len(_schemas)>=128:_schemas.clear()
        fields=selected if selected is not None else tuple((p.identifier,getattr(p,'is_array',False)) for p in value.bl_rna.properties
            if p.identifier not in _presentation and (not node or p.identifier not in _node_presentation)
            and not p.is_readonly and p.type in ('BOOLEAN','INT','FLOAT','STRING','ENUM'))
        _schemas[key]=(fields,attrgetter(*(name for name,_ in fields)) if fields else None)
    fields,read=_schemas[key]
    if read is None:return {}
    items=read(value)
    if len(fields)==1:items=(items,)
    result={name:item for (name,_),item in zip(fields,items)}
    for name,is_array in fields:
        item=result[name]
        if is_array:result[name]=list(item)
        elif isinstance(item,set):result[name]=sorted(item)
    return result


def raw_hash(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,
        separators=(',',':'),allow_nan=False).encode('utf8')).hexdigest()


def buffer_hash(collection,prop,width=1,code='f'):
    values=array(code,[0])*len(collection)*width
    collection.foreach_get(prop,values)
    return hashlib.sha256(values.tobytes()).hexdigest()


def material_signature(material,cache,*,canonical_paths=False):
    if material is None:return None
    key=('material2',material.as_pointer(),canonical_paths)
    if key not in cache:
        if material.get('bc_static_material_graph_v1'):
            from building_creator.blender.material_resources import capture
            from building_creator.application.commands.material_resources import semantic_hash
            try:state={'sha256':semantic_hash(capture(material,explicit=True))}
            except (ValueError,RuntimeError) as exc:state={'invalid_static_resource':str(exc)}
            # Static resources have a complete, versioned shader observation.
            # Preserve the old native signature byte contract for legacy IDs.
            values=['static_material_graph_v1',{'receipt':material['bc_static_material_graph_v1'],**state}]
        else:
            settings={k:getattr(material,k) for k in ('surface_render_method','use_backface_culling','displacement_method') if hasattr(material,k)}
            values=[list(material.diffuse_color),material.use_nodes,settings,
                    node_signature(material.node_tree,cache,canonical_paths=canonical_paths) if material.use_nodes and material.node_tree else None]
        cache[key]=raw_hash(values)
    return cache[key]


def curve_mapping_facts(node):
    mapping=getattr(node,'mapping',None)
    if not isinstance(mapping,bpy.types.CurveMapping):return None
    curves=[]
    for curve in mapping.curves:
        points=[]
        for point in curve.points:
            settings=semantic_values(point)
            settings.pop('select',None);settings.pop('selected',None)
            points.append(settings)
        curves.append([semantic_values(curve),points])
    return [semantic_values(mapping),curves]


def node_signature(group,cache,stack=(),*,canonical_paths=False,curve_mappings=False,id_resolver=None):
    key=('nodes2',group.as_pointer(),canonical_paths,curve_mappings,bool(id_resolver))
    if key in cache:return cache[key]
    if group.as_pointer() in stack:return 'recursive-node-group'
    nodes=list(group.nodes);indices={n.as_pointer():i for i,n in enumerate(nodes)}
    values=[]
    for n in nodes:
        defaults=[]
        for socket in (*n.inputs,*n.outputs):
            if not hasattr(socket,'default_value'):continue
            v=socket.default_value
            if v is None or isinstance(v,(bool,int,float,str)):defaults.append(v)
            elif isinstance(v,bpy.types.ID):defaults.append(id_resolver(v) if id_resolver else [v.bl_rna.identifier,v.name_full])
            else:defaults.append(list(v))
        nested=node_signature(n.node_tree,cache,(*stack,group.as_pointer()),canonical_paths=canonical_paths,curve_mappings=curve_mappings,id_resolver=id_resolver) if getattr(n,'node_tree',None) else None
        extra={}
        if curve_mappings:
            mapping=curve_mapping_facts(n)
            if mapping is not None:extra['curve_mapping']=mapping
        if id_resolver:
            extra['native_refs']={p.identifier:id_resolver(getattr(n,p.identifier)) for p in n.bl_rna.properties
                                  if p.identifier not in ('rna_type','id_data') and p.type=='POINTER' and isinstance(getattr(n,p.identifier,None),bpy.types.ID)}
        if hasattr(n,'color_ramp'):
            extra['ramp']=[n.color_ramp.interpolation,[(e.position,list(e.color)) for e in n.color_ramp.elements]]
        if getattr(n,'image',None):
            im=n.image
            im_key=('image2',im.as_pointer(),canonical_paths)
            if im_key not in cache:
                import numpy as np
                arr=np.empty(len(im.pixels),dtype=np.float32)
                im.pixels.foreach_get(arr)
                path=im.filepath
                if canonical_paths and im.source=='FILE' and path:
                    path=str(Path(bpy.path.abspath(path,library=im.library)).resolve())
                cache[im_key]=[path,list(im.size),im.source,im.colorspace_settings.name,hashlib.sha256(memoryview(arr)).hexdigest()]
            extra['image']=cache[im_key]
            if im.get('bc_static_material_image_v1'):
                extra['copied_image_interpretation']=[im.alpha_mode,im.is_float,im.use_half_precision,im['bc_static_material_image_v1']]
        values.append([n.bl_idname,semantic_values(n),defaults,nested,extra])
    links=[(indices[l.from_node.as_pointer()],l.from_socket.identifier,indices[l.to_node.as_pointer()],l.to_socket.identifier) for l in group.links]
    cache[key]=raw_hash([group.get('bc_contract_id'),group.get('bc_socket_map'),values,links])
    return cache[key]


def mesh_signature(mesh):
    fields=[('vertices',len(mesh.vertices),buffer_hash(mesh.vertices,'co',3)),
            ('edges',len(mesh.edges),buffer_hash(mesh.edges,'vertices',2,'i')),
            ('loops',len(mesh.loops),buffer_hash(mesh.loops,'vertex_index',code='i')),
            ('polygons',len(mesh.polygons),buffer_hash(mesh.polygons,'loop_start',code='i'),
             buffer_hash(mesh.polygons,'loop_total',code='i'),buffer_hash(mesh.polygons,'material_index',code='i'),
             buffer_hash(mesh.polygons,'use_smooth',code='b'))]
    for layer in mesh.uv_layers:
        fields.append(('uv',layer.name,buffer_hash(layer.data,'uv',2)))
    if mesh.get('bc_mesh_layers_contract')==1:
        fields.append(('uv_selection',mesh.uv_layers.active.name if mesh.uv_layers.active else None,
                       [(uv.name,uv.active_render) for uv in mesh.uv_layers]))
    # Owned semantic/trim attributes and vertex colors are part of realization.
    layouts={'FLOAT':('value',1,'f'),'INT':('value',1,'i'),'BOOLEAN':('value',1,'b'),
             'FLOAT_VECTOR':('vector',3,'f'),'FLOAT2':('vector',2,'f'),
             'FLOAT_COLOR':('color',4,'f'),'BYTE_COLOR':('color',4,'f')}
    if mesh.get('bc_mesh_layers_contract')==1:layouts['INT8']=('value',1,'b')
    for attr in mesh.attributes:
        if attr.name.startswith('.') or attr.name in ('position','UVMap','material_index','sharp_face'):continue
        if attr.data_type in layouts:
            prop,width,code=layouts[attr.data_type]
            fields.append(('attribute',attr.name,attr.domain,attr.data_type,buffer_hash(attr.data,prop,width,code)))
    if mesh.get('bc_corner_normals_contract')==1:
        fields.append(('normals',buffer_hash(mesh.corner_normals,'vector',3)))
    if mesh.shape_keys:
        fields.append(('shape_keys',[(k.name,k.value,buffer_hash(k.data,'co',3)) for k in mesh.shape_keys.key_blocks]))
    return raw_hash(fields)


def _facts(obj,cache,version,canonical_paths):
    cache={} if cache is None else cache
    value={'observation_version':version,'matrix':[[round(v,6) for v in row] for row in obj.matrix_world],
           'type':obj.type,'visible':[obj.hide_viewport,obj.hide_render],'modifiers':[]}
    for m in obj.modifiers:
        item=[m.type,semantic_values(m)]
        if m.type=='NODES' and m.node_group:
            from building_creator.blender.geometry_nodes.contracts import read_input
            mapping=json.loads(m.node_group.get('bc_socket_map','{}'))
            inputs={}
            for key,identifier in mapping.items():
                if key in ('geometry_in','geometry_out'):continue
                v=read_input(m,identifier)
                inputs[key]=v if v is None or isinstance(v,(int,float,str,bool)) else list(v)
            item.extend([node_signature(m.node_group,cache,canonical_paths=canonical_paths),inputs])
        value['modifiers'].append(item)
    if obj.type=='MESH':
        key=('mesh2',obj.data.as_pointer())
        if key not in cache:cache[key]=mesh_signature(obj.data)
        value['mesh']=cache[key]
        value['materials']=[(slot.link,material_signature(slot.material,cache,canonical_paths=canonical_paths)) for slot in obj.material_slots]
        if obj.vertex_groups:
            value['vertex_weights']=[[(g.group,g.weight) for g in v.groups] for v in obj.data.vertices]
    elif obj.type=='LIGHT':value.update(energy=obj.data.energy,color=list(obj.data.color))
    if obj.rigid_body:value['rigid_body']=semantic_values(obj.rigid_body)
    return value


def facts(obj,cache=None):
    cache={} if cache is None else cache
    version=obj.get('bc_observation_version',VERSION)
    if version not in (2,3):version=2
    value=_facts(obj,cache,version,version==3)
    if version==2 and obj.get('bc_realized_hash') and digest(value)!=obj['bc_realized_hash']:
        # Old v2 snapshots commonly recorded absolute image paths. Blender's
        # Save As may rewrite those as equivalent relative paths. Accept the
        # alternate representation only if the COMPLETE observation (including
        # every pixel and geometry/node input) exactly matches the saved hash.
        # Never restamp, repair, or ignore a mismatching native edit here.
        absolute=_facts(obj,cache,2,True)
        if digest(absolute)==obj['bc_realized_hash']:return absolute
    return value


def fingerprint(obj,cache=None):
    version=obj.get('bc_observation_version',1)
    if version==1:
        from building_creator.blender.adapters.execution import object_facts
        return digest(object_facts(obj,materials=cache))
    if version not in (2,VERSION):raise ValueError('Unsupported realization observation version')
    return digest(facts(obj,cache))
