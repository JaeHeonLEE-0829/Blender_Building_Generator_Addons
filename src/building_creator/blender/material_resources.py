"""Static shader capture/application behind the native boundary.

No source ID or path is changed. A copy is accepted only after its complete
typed capture equals the input. Existing transaction allocation scopes own it.
"""
from array import array
from copy import deepcopy
import hashlib
import json
import sys
import math

import bpy

from building_creator.application.commands import material_resources as data
from building_creator.core.values import canonical_json,digest
from building_creator.blender.resource_ownership import ResourceOwner,scope,created
from building_creator.blender.adapters.execution import main_thread

_SKIP={'rna_type','name','name_full','use_fake_user','use_extra_user','tag',
       'is_embedded_data','is_evaluated','is_missing','is_runtime_data','users',
       'active_input_index','active_output_index'}
_IMAGE_RECEIPT='bc_static_material_image_v1'
MATERIAL_RECEIPT='bc_static_material_graph_v1'
_DERIVED_MATERIAL_KEYS={'bc_material_key','bc_material_fingerprint','bc_material_observation_version',MATERIAL_RECEIPT}


def _image_from_pixels(pixels, *, width, height, color_space, alpha_mode,
                       float_buffer, source_kind, half_precision,metadata=None):
    image=created('images',bpy.data.images.new('BC copied material pixels',width=width,height=height,alpha=True,float_buffer=float_buffer))
    image.colorspace_settings.name=color_space;image.alpha_mode=alpha_mode;image.use_half_precision=half_precision
    image.pixels.foreach_set(pixels);image.pack()
    if source_kind=='GENERATED' and float_buffer and alpha_mode=='STRAIGHT':image.alpha_mode='CHANNEL_PACKED'
    canonical=array('f',pixels)
    if sys.byteorder!='little':canonical.byteswap()
    image[_IMAGE_RECEIPT]=canonical_json({'source_kind':source_kind,'alpha_mode':alpha_mode,
        'realized':{'sha256':hashlib.sha256(canonical.tobytes()).hexdigest(),'alpha_mode':image.alpha_mode,'source_kind':image.source,
                    'color_space':image.colorspace_settings.name,'float_buffer':image.is_float,'half_precision':image.use_half_precision}})
    if metadata is not None:_restore_state(image,metadata)
    return image


def clone_image(source):
    """Explicit static native copy, including unknown image custom properties.

    Native Image.copy/filepath clearing can lose GENERATED float pixels. Use the
    same independent pixel realization as portable materials without imposing
    their transport-size limit on the existing 256MiB native ground copy path.
    """
    main_thread();width,height=source.size
    if source.source not in ('FILE','GENERATED') or not source.has_data or len(source.pixels)!=width*height*4 or width*height*16>256*1024**2:
        raise ValueError('Native ground image copy requires available static RGBA pixels within256MiB')
    if getattr(source,'is_multiview',False) or source.type=='MULTILAYER':raise ValueError('Bake multilayer/multiview images explicitly before an independent static ground copy')
    pixels=array('f',[0])*len(source.pixels);source.pixels.foreach_get(pixels)
    if not all(math.isfinite(v) for v in pixels):raise ValueError('Native source image has non-finite pixels; original is preserved')
    kind,alpha=source.source,source.alpha_mode;receipt=json.loads(source.get(_IMAGE_RECEIPT,'null'))
    if receipt is not None:
        canonical=array('f',pixels)
        if sys.byteorder!='little':canonical.byteswap()
        actual={'sha256':hashlib.sha256(canonical.tobytes()).hexdigest(),'alpha_mode':source.alpha_mode,'source_kind':source.source,
                'color_space':source.colorspace_settings.name,'float_buffer':source.is_float,'half_precision':source.use_half_precision}
        # This is an explicitly requested new copy. Edited source pixels/flags
        # are captured as actual FILE inputs; observational capture stays strict.
        if actual==receipt['realized']:kind,alpha=receipt['source_kind'],receipt['alpha_mode']
    def copy_value(value):
        if isinstance(value,bpy.types.ID):return value
        if hasattr(value,'to_dict'):return {k:copy_value(v) for k,v in value.to_dict().items()}
        if hasattr(value,'to_list'):return [copy_value(v) for v in value.to_list()]
        if isinstance(value,dict):return {k:copy_value(v) for k,v in value.items()}
        if isinstance(value,(list,tuple)):return [copy_value(v) for v in value]
        return deepcopy(value)
    owner=ResourceOwner()
    try:
        with scope(owner):
            copied=_image_from_pixels(pixels,width=width,height=height,color_space=source.colorspace_settings.name,
                alpha_mode=alpha,float_buffer=source.is_float,source_kind=kind,half_precision=source.use_half_precision)
            for name in ('display_aspect','use_view_as_render','seam_margin'):
                if hasattr(source,name):setattr(copied,name,getattr(source,name))
            for key in source.keys():
                if key!=_IMAGE_RECEIPT:copied[key]=copy_value(source[key])
            observed=array('f',[0])*len(copied.pixels);copied.pixels.foreach_get(observed)
            if observed!=pixels:raise ValueError('Independent native image pixels failed exact verification')
            copied.use_fake_user=False
        return copied
    except BaseException:
        owned=[v for v in bpy.data.images if owner.owns('images',v)]
        if owned:bpy.data.batch_remove(owned)
        raise


def _plain(value):
    if isinstance(value,bpy.types.ID):raise ValueError('Static material has an unresolved native ID reference')
    if hasattr(value,'to_dict'):return {k:_plain(v) for k,v in value.to_dict().items()}
    if hasattr(value,'to_list'):return [_plain(v) for v in value.to_list()]
    if isinstance(value,dict):return {k:_plain(v) for k,v in value.items()}
    if isinstance(value,(list,tuple,set)):return [_plain(v) for v in value]
    if value is None or type(value) in (bool,int,float,str):return value
    try:return [_plain(v) for v in value]
    except TypeError as exc:raise ValueError('Unsupported static material value') from exc


def _properties(value,skip=()):
    result={}
    for prop in value.bl_rna.properties:
        name=prop.identifier
        if name in _SKIP or name in skip or prop.is_readonly or prop.type not in ('BOOLEAN','INT','FLOAT','STRING','ENUM'):continue
        item=getattr(value,name)
        result[name]=sorted(item) if isinstance(item,set) else _plain(item)
    canonical_json(result)
    return result


def _custom(value):
    excluded={'_RNA_UI'}|(_DERIVED_MATERIAL_KEYS if isinstance(value,bpy.types.Material) else {MATERIAL_RECEIPT})
    return {k:_plain(value[k]) for k in value.keys() if k not in excluded} if hasattr(value,'keys') else {}


def _state(value,skip=()):return {'properties':_properties(value,skip),'custom':_custom(value)}


def _socket(value):
    result={'name':value.name,'type':value.bl_socket_idname if hasattr(value,'bl_socket_idname') else value.bl_idname}
    if hasattr(value,'default_value'):result['default']=_plain(value.default_value)
    return result


def _ramp(value):
    return {'properties':_properties(value),'elements':[[e.position,list(e.color)] for e in value.elements]}


def _curves(value):
    return {'properties':_properties(value),'curves':[
        {'properties':_properties(c),'points':[[list(p.location),p.handle_type] for p in c.points]} for c in value.curves]}


def _builtin_node(kind):
    cls=getattr(bpy.types,kind,None)
    if (cls is None or cls.__module__ not in ('bpy.types','bpy_types') or
            not issubclass(cls,bpy.types.Node) or kind=='ShaderNodeScript'):
        raise ValueError('Only native static shader nodes are supported: '+str(kind))


def capture(material,*,explicit=False):
    main_thread()
    from building_creator.blender.ground_sources import validate_materials
    validate_materials([material])
    trees={};images={};known={}
    def image(value):
        if getattr(value,'animation_data',None) or value.source not in ('FILE','GENERATED') or value.channels!=4:raise ValueError('Static material needs a single RGBA image; preserve the original')
        width,height=value.size;pixels=array('f',[0])*len(value.pixels);value.pixels.foreach_get(pixels)
        if sys.byteorder!='little':pixels.byteswap()
        raw=pixels.tobytes();source_kind=value.source;alpha=value.alpha_mode
        receipt=json.loads(value.get(_IMAGE_RECEIPT,'null'))
        if receipt is not None:
            actual={'sha256':hashlib.sha256(raw).hexdigest(),'alpha_mode':value.alpha_mode,'source_kind':value.source,
                    'color_space':value.colorspace_settings.name,'float_buffer':value.is_float,'half_precision':value.use_half_precision}
            if actual!=receipt['realized']:
                if not explicit:raise ValueError('Copied static material image was edited; preserve and resolve its actual inputs')
            else:source_kind=receipt['source_kind'];alpha=receipt['alpha_mode']
        metadata={'properties':{},'custom':{k:_plain(value[k]) for k in value.keys() if k not in (_IMAGE_RECEIPT,'_RNA_UI')}}
        for field in ('display_aspect','use_view_as_render','seam_margin'):
            prop=value.bl_rna.properties[field];actual=_plain(getattr(value,field))
            default=_plain(prop.default_array) if prop.is_array else prop.default
            if actual!=default:metadata['properties'][field]=actual
        item=data.image(raw,width,height,color_space=value.colorspace_settings.name,alpha_mode=alpha,
                        float_buffer=value.is_float,source_kind=source_kind,half_precision=value.use_half_precision,
                        metadata=metadata if any(metadata.values()) else None)
        key='img_'+digest(item);images.setdefault(key,item);return key
    def tree(value):
        pointer=value.as_pointer()
        if pointer in known:return known[pointer]
        if value.bl_idname!='ShaderNodeTree' or value.animation_data:raise ValueError('Only static native shader trees can be copied')
        key='t'+str(len(known));known[pointer]=key
        result={'settings':_state(value),'interface':[],'nodes':[],'links':[]};trees[key]=result
        for socket in value.interface.items_tree:
            if socket.item_type!='SOCKET':raise ValueError('Shader group interface panels need an explicit supported layout contract')
            item=_socket(socket);item.update(in_out=socket.in_out,settings=_properties(socket,('socket_type','in_out','default_value')))
            result['interface'].append(item)
        nodes=list(value.nodes);indices={n.as_pointer():i for i,n in enumerate(nodes)}
        for node in nodes:
            _builtin_node(node.bl_idname)
            row={'type':node.bl_idname,'settings':_state(node),'inputs':list(map(_socket,node.inputs)),
                 'outputs':list(map(_socket,node.outputs)),'references':{},'extra':{}}
            if node.parent:row['extra']['parent']=indices[node.parent.as_pointer()]
            if getattr(node,'node_tree',None):row['references']['tree']=tree(node.node_tree)
            if getattr(node,'image',None):row['references']['image']=image(node.image)
            for prop in node.bl_rna.properties:
                if prop.type=='POINTER' and prop.identifier not in ('rna_type','parent','node_tree','image'):
                    target=getattr(node,prop.identifier,None)
                    if isinstance(target,bpy.types.ID):raise ValueError('Static shader references an external native ID: '+prop.identifier)
            for field in ('texture_mapping','color_mapping'):
                target=getattr(node,field,None)
                if target:
                    row['extra'][field]={'properties':_properties(target)}
                    if hasattr(target,'color_ramp'):row['extra'][field]['ramp']=_ramp(target.color_ramp)
            if hasattr(node,'color_ramp'):row['extra']['ramp']=_ramp(node.color_ramp)
            if hasattr(node,'mapping') and isinstance(node.mapping,bpy.types.CurveMapping):row['extra']['curves']=_curves(node.mapping)
            result['nodes'].append(row)
        for link in value.links:
            result['links'].append([indices[link.from_node.as_pointer()],list(link.from_node.outputs).index(link.from_socket),
                                   indices[link.to_node.as_pointer()],list(link.to_node.inputs).index(link.to_socket)])
        return key
    if material.use_nodes:
        root=tree(material.node_tree)
    else:
        root='t0';trees[root]={'settings':{'properties':{},'custom':{}},'interface':[],'nodes':[],'links':[]}
    return data.record({'backend':{'family':'Blender','version':[5,2],'kind':'SHADER'},'material':_state(material),
        'root':root,'trees':trees,'images':images,'extensions':{}})


def _assign(value,properties):
    for key,item in properties.items():
        prop=value.bl_rna.properties.get(key)
        if key in _SKIP or prop is None or prop.is_readonly or prop.type not in ('BOOLEAN','INT','FLOAT','STRING','ENUM'):
            raise ValueError('Static material property is not writable on this Blender: '+key)
        if prop.type=='ENUM' and prop.is_enum_flag:item=set(item)
        try:setattr(value,key,item)
        except (AttributeError,TypeError,ValueError) as exc:raise ValueError('Static material property cannot be restored: '+key) from exc


def _restore_state(value,state):
    if set(state)!={'properties','custom'}:raise ValueError('Invalid native shader state')
    _assign(value,state['properties'])
    for key,item in state['custom'].items():value[key]=deepcopy(item)


def _restore_ramp(value,state):
    _assign(value,state['properties']);elements=state['elements']
    if not 2<=len(elements)<=256:raise ValueError('Unsupported color ramp size')
    while len(value.elements)>2:value.elements.remove(value.elements[-1])
    value.elements[0].position=elements[0][0];value.elements[0].color=elements[0][1]
    value.elements[1].position=elements[-1][0];value.elements[1].color=elements[-1][1]
    for position,color in elements[1:-1]:value.elements.new(position).color=color


def _restore_curves(value,state):
    value.initialize();_assign(value,state['properties'])
    if len(value.curves)!=len(state['curves']):raise ValueError('Shader curve mapping channel mismatch')
    for curve,saved in zip(value.curves,state['curves']):
        _assign(curve,saved['properties']);points=saved['points']
        if not 2<=len(points)<=1024:raise ValueError('Unsupported shader curve size')
        while len(curve.points)>2:curve.points.remove(curve.points[-1])
        for target,(location,handle) in zip(curve.points,(points[0],points[-1])):target.location=location;target.handle_type=handle
        for location,handle in points[1:-1]:curve.points.new(*location).handle_type=handle
    value.update()


def realize(record,*,name='BC copied static material'):
    """Return an independent copy, or remove exactly its own new native IDs."""
    main_thread();graph=data.validate(record)
    if tuple(bpy.app.version[:2])!=(5,2):raise ValueError('Static shader resources require the declared Blender 5.2 backend')
    owner=ResourceOwner()
    try:
        with scope(owner):
            material=created('materials',bpy.data.materials.new(name));trees={};images={}
            if not graph['material']['properties'].get('use_nodes'):
                _restore_state(material,graph['material'])
            else:
                material.use_nodes=True;trees[graph['root']]=material.node_tree
                for key in graph['trees']:
                    if key not in trees:trees[key]=created('node_groups',bpy.data.node_groups.new('BC copied shader group','ShaderNodeTree'))
                for key,item in graph['images'].items():
                    pixels=array('f');pixels.frombytes(data.image_bytes(item))
                    if sys.byteorder!='little':pixels.byteswap()
                    images[key]=_image_from_pixels(pixels,metadata=item.get('metadata'),**{field:item[field] for field in ('width','height','color_space','alpha_mode','float_buffer','source_kind','half_precision')})
                for key,state in graph['trees'].items():
                    tree=trees[key];tree.nodes.clear();_restore_state(tree,state['settings'])
                    for saved in state['interface']:
                        socket=tree.interface.new_socket(name=saved['name'],in_out=saved['in_out'],socket_type=saved['type']);_assign(socket,saved['settings'])
                        if 'default' in saved:socket.default_value=saved['default']
                for key,state in graph['trees'].items():
                    tree=trees[key]
                    for saved in state['nodes']:
                        _builtin_node(saved['type']);node=tree.nodes.new(saved['type'])
                        if 'tree' in saved['references']:node.node_tree=trees[saved['references']['tree']]
                        if 'image' in saved['references']:node.image=images[saved['references']['image']]
                        _restore_state(node,saved['settings'])
                        for field in ('texture_mapping','color_mapping'):
                            if field in saved['extra']:
                                target=getattr(node,field);_assign(target,saved['extra'][field]['properties'])
                                if 'ramp' in saved['extra'][field]:_restore_ramp(target.color_ramp,saved['extra'][field]['ramp'])
                        if 'ramp' in saved['extra']:_restore_ramp(node.color_ramp,saved['extra']['ramp'])
                        if 'curves' in saved['extra']:_restore_curves(node.mapping,saved['extra']['curves'])
                        for target,description in ((node.inputs,saved['inputs']),(node.outputs,saved['outputs'])):
                            if len(target)!=len(description):raise ValueError('Native shader socket layout differs from saved resource')
                            for actual,item in zip(target,description):
                                if _socket(actual)['type']!=item['type'] or actual.name!=item['name']:raise ValueError('Native shader socket identity differs from saved resource')
                                if 'default' in item:actual.default_value=item['default']
                    for i,saved in enumerate(state['nodes']):
                        if 'parent' in saved['extra']:
                            tree.nodes[i].parent=tree.nodes[saved['extra']['parent']]
                            if 'location' in saved['settings']['properties']:tree.nodes[i].location=saved['settings']['properties']['location']
                    # Creating a later output can change Blender's active output.
                    for i,saved in enumerate(state['nodes']):
                        if 'is_active_output' in saved['settings']['properties']:_assign(tree.nodes[i],{'is_active_output':saved['settings']['properties']['is_active_output']})
                    for source,out,target,slot in state['links']:tree.links.new(tree.nodes[source].outputs[out],tree.nodes[target].inputs[slot])
                _restore_state(material,graph['material'])
            if capture(material)!=record:raise ValueError('Copied static shader failed exact typed round-trip verification')
            material[MATERIAL_RECEIPT]=record['sha256']
            material['bc_material_observation_version']=2
        return material
    except BaseException:
        owned=[value for kind in owner.ids for value in getattr(bpy.data,kind) if owner.owns(kind,value)]
        if owned:bpy.data.batch_remove(owned)
        raise
