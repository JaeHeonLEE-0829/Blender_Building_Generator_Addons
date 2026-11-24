"""Versioned static shader dependencies, copied values only; no Blender imports.

This is an input resource for the existing adapters, never another scene model.
Native capture/application must still prove a round trip before publication.
"""
from copy import deepcopy
from array import array
import base64
import hashlib
import math
import sys
import zlib

from building_creator.core.values import canonical_json, digest

FORMAT='org.buildingcreator.material_graph'
VERSION='1.0.0'
IMAGE_METADATA_VERSION='1.1.0'
MAX_IMAGE_BYTES=64*1024**2
MAX_TOTAL_IMAGE_BYTES=256*1024**2
MAX_TREES=64
MAX_NODES=2048
ASSET_KEY='org.buildingcreator.material_graphs'
CAPABILITY='STATIC_MATERIAL_GRAPH_V1'
IMAGE_METADATA_CAPABILITY='STATIC_MATERIAL_GRAPH_IMAGE_METADATA_V1'
SUPPORTED_CAPABILITIES=(CAPABILITY,IMAGE_METADATA_CAPABILITY)


def image(raw, width, height, *, color_space, alpha_mode='STRAIGHT', float_buffer=True,
          source_kind='GENERATED', half_precision=True,metadata=None):
    value={'encoding':'zlib-rgba32f-le','width':width,'height':height,
           'color_space':color_space,'alpha_mode':alpha_mode,'float_buffer':float_buffer,
           'source_kind':source_kind,'half_precision':half_precision,
           'sha256':hashlib.sha256(raw).hexdigest(),
           'payload':base64.b64encode(zlib.compress(raw)).decode('ascii')}
    if metadata is not None:value['metadata']=deepcopy(metadata)
    image_bytes(value)
    return value


def image_bytes(value):
    fields={'encoding','width','height','color_space','alpha_mode','float_buffer','source_kind','half_precision','sha256','payload'}
    if isinstance(value,dict) and 'metadata' in value:fields.add('metadata')
    if not isinstance(value,dict) or set(value)!=fields:
        raise ValueError('Invalid static material image record')
    if 'metadata' in value:
        state=value['metadata'];_state(state);canonical_json(state)
        properties=state['properties']
        if set(properties)-{'display_aspect','use_view_as_render','seam_margin'} or set(state['custom'])&{'bc_static_material_image_v1','_RNA_UI'}:
            raise ValueError('Unsupported image metadata property; preserve original input')
        if 'display_aspect' in properties and (not isinstance(properties['display_aspect'],list) or len(properties['display_aspect'])!=2 or any(type(v) not in (int,float) or not math.isfinite(v) or v<=0 for v in properties['display_aspect'])):
            raise ValueError('Invalid image display aspect')
        if 'use_view_as_render' in properties and type(properties['use_view_as_render']) is not bool:raise ValueError('Invalid image display interpretation')
        if 'seam_margin' in properties and (type(properties['seam_margin']) is not int or properties['seam_margin']<0):raise ValueError('Invalid image seam margin')
    if value['encoding']!='zlib-rgba32f-le':raise ValueError('Unsupported material pixel encoding')
    width,height=value['width'],value['height']
    if any(type(v) is not int or v<1 for v in (width,height)):raise ValueError('Invalid material image dimensions')
    expected=width*height*16
    if expected>MAX_IMAGE_BYTES:raise ValueError('Static material image exceeds 64MiB decoded pixels')
    if not isinstance(value['payload'],str) or len(value['payload'])>4*((MAX_IMAGE_BYTES+MAX_IMAGE_BYTES//1000+64)//3+1):raise ValueError('Material image transfer is too large')
    if not isinstance(value['color_space'],str) or not value['color_space'] or not isinstance(value['alpha_mode'],str):raise ValueError('Material image color interpretation is missing')
    if type(value['float_buffer']) is not bool:raise ValueError('Material image storage interpretation is missing')
    if value['source_kind'] not in ('FILE','GENERATED') or type(value['half_precision']) is not bool:raise ValueError('Unsupported static image source/precision interpretation')
    try:
        compressed=base64.b64decode(value['payload'],validate=True)
        decoder=zlib.decompressobj();raw=decoder.decompress(compressed,expected+1)
    except (ValueError,zlib.error) as exc:raise ValueError('Invalid material image bytes') from exc
    if len(raw)!=expected or not decoder.eof or decoder.unused_data or decoder.unconsumed_tail:
        raise ValueError('Partial, oversized or trailing material image bytes')
    if hashlib.sha256(raw).hexdigest()!=value['sha256']:raise ValueError('Material image hash mismatch')
    pixels=array('f');pixels.frombytes(raw)
    if sys.byteorder!='little':pixels.byteswap()
    if not all(math.isfinite(v) for v in pixels):raise ValueError('Material image has non-finite pixels')
    return raw


def record(graph):
    version=IMAGE_METADATA_VERSION if any('metadata' in v for v in graph.get('images',{}).values()) else VERSION
    result={'format':FORMAT,'version':version,'graph':deepcopy(graph),'sha256':digest(graph)}
    validate(result)
    return result


def _socket(socket):
    if not isinstance(socket,dict) or not {'name','type'}<=set(socket):raise ValueError('Material socket description is missing')
    if not isinstance(socket['name'],str) or not isinstance(socket['type'],str):raise ValueError('Invalid material socket identity')


def _state(value):
    if not isinstance(value,dict) or set(value)!={'properties','custom'} or not all(isinstance(v,dict) for v in value.values()):raise ValueError('Invalid static material native state')


def validate(value):
    if not isinstance(value,dict) or set(value)!={'format','version','graph','sha256'} or value['format']!=FORMAT or value['version'] not in (VERSION,IMAGE_METADATA_VERSION):
        raise ValueError('Unsupported static material resource version; preserve its original bytes')
    graph=value['graph'];canonical_json(graph)
    if digest(graph)!=value['sha256']:raise ValueError('Static material graph hash mismatch')
    if not isinstance(graph,dict) or set(graph)!={'backend','material','root','trees','images','extensions'}:
        raise ValueError('Invalid static material resource graph')
    if graph['backend']!={'family':'Blender','version':[5,2],'kind':'SHADER'}:raise ValueError('Unsupported material graph backend')
    if not isinstance(graph['material'],dict) or not isinstance(graph['extensions'],dict):raise ValueError('Invalid material settings/extensions')
    _state(graph['material'])
    trees,images=graph['trees'],graph['images']
    if not isinstance(trees,dict) or not 1<=len(trees)<=MAX_TREES or graph['root'] not in trees:raise ValueError('Material root tree is missing or too large')
    if not isinstance(images,dict) or len(images)>64:raise ValueError('Invalid material image registry')
    total=0
    for key,item in images.items():
        if 'metadata' in item and value['version']!=IMAGE_METADATA_VERSION:raise ValueError('Image metadata requires the explicit1.1 resource version')
        if key!='img_'+digest(item):raise ValueError('Material image identity differs from its content')
        total+=len(image_bytes(item))
        if total>MAX_TOTAL_IMAGE_BYTES:raise ValueError('Material image dependencies exceed 256MiB')
    edges={key:set() for key in trees};used_images=set();nodes_total=0
    for key,tree in trees.items():
        if not isinstance(tree,dict) or set(tree)!={'settings','interface','nodes','links'}:raise ValueError('Invalid shader tree structure')
        if not isinstance(tree['settings'],dict) or not isinstance(tree['interface'],list):raise ValueError('Invalid shader tree settings/interface')
        _state(tree['settings'])
        for socket in tree['interface']:
            _socket(socket)
            if socket.get('in_out') not in ('INPUT','OUTPUT'):raise ValueError('Invalid group socket direction')
        nodes=tree['nodes'];nodes_total+=len(nodes) if isinstance(nodes,list) else MAX_NODES+1
        if not isinstance(nodes,list) or nodes_total>MAX_NODES:raise ValueError('Material graph node limit exceeded')
        for node in nodes:
            if not isinstance(node,dict) or set(node)!={'type','settings','inputs','outputs','references','extra'}:raise ValueError('Invalid shader node description')
            kind=node['type']
            if not isinstance(kind,str) or (not kind.startswith('ShaderNode') and kind not in ('NodeGroupInput','NodeGroupOutput','NodeReroute','NodeFrame')) or kind=='ShaderNodeScript':raise ValueError('Executable or unsupported material node')
            if not all(isinstance(node[field],dict) for field in ('settings','references','extra')):raise ValueError('Invalid shader node state')
            _state(node['settings'])
            settings=node['settings'].get('properties',node['settings'])
            if not isinstance(settings,dict) or any(k in settings and settings[k] for k in ('filepath','filepath_raw','script','text')):raise ValueError('External executable/file references are not material dependencies')
            for field in ('inputs','outputs'):
                if not isinstance(node[field],list):raise ValueError('Invalid shader sockets')
                for socket in node[field]:_socket(socket)
            if set(node['references'])-{'tree','image'}:raise ValueError('Unresolved native material dependency')
            for name,target in node['references'].items():
                if name=='tree':
                    if target not in trees:raise ValueError('Material group dependency is missing')
                    edges[key].add(target)
                else:
                    if target not in images:raise ValueError('Material image dependency is missing')
                    used_images.add(target)
            if kind=='ShaderNodeGroup' and 'tree' not in node['references']:raise ValueError('Material group node has no explicit tree')
        if not isinstance(tree['links'],list):raise ValueError('Invalid material links')
        targets=set()
        for link in tree['links']:
            if not isinstance(link,list) or len(link)!=4 or any(type(i) is not int or i<0 for i in link):raise ValueError('Invalid material socket link')
            source,out,target,slot=link
            if source>=len(nodes) or target>=len(nodes) or out>=len(nodes[source]['outputs']) or slot>=len(nodes[target]['inputs']):raise ValueError('Material link points outside its actual sockets')
            if (target,slot) in targets:raise ValueError('Multiple shader links require an explicit supported socket contract')
            targets.add((target,slot))
    active=set();visited=set()
    def visit(key):
        if key in active:raise ValueError('Cyclic shader group dependency')
        if key in visited:return
        active.add(key)
        for target in edges[key]:visit(target)
        active.remove(key);visited.add(key)
    visit(graph['root'])
    if visited!=set(trees) or used_images!=set(images):raise ValueError('Unused or disconnected material resource dependency')
    return deepcopy(graph)


def required_capabilities(records):
    result={CAPABILITY}
    if any(v['version']==IMAGE_METADATA_VERSION for v in records):result.add(IMAGE_METADATA_CAPABILITY)
    return result


def geometry_resources(asset,geometry,resources=None):
    """Resolve a content pool without copying image payloads into each plan part.

    Asset metadata stays immutable. Native sources can supply additional copied
    resources; declarative Assets carry their own pool beside their geometry.
    """
    pool={};declared=asset.get('extensions',{}).get(ASSET_KEY,{})
    if not isinstance(declared,dict) or not isinstance(resources or {},dict):raise ValueError('Invalid static material resource pool')
    for source in (declared,resources or {}):
        for key,record in source.items():
            validate(record)
            if key!=record['sha256']:raise ValueError('Static material resource identity mismatch')
            if key in pool and pool[key]!=record:raise ValueError('Conflicting immutable static material resource')
            pool[key]=record
    result=deepcopy(geometry);used=set()
    refs=result.get('material_resources',{})
    if not isinstance(refs,dict):raise ValueError('Invalid geometry material resource references')
    for role,value in tuple(refs.items()):
        if not isinstance(role,str) or role not in result.get('materials',[]):raise ValueError('Static shader refers to an absent material role')
        if isinstance(value,dict):
            validate(value);key=value['sha256']
            if key in pool and pool[key]!=value:raise ValueError('Conflicting immutable static material resource')
            pool[key]=deepcopy(value);refs[role]=key
        elif isinstance(value,str):key=value
        else:raise ValueError('Invalid static material reference')
        if key not in pool:raise ValueError('Static material resource is missing')
        used.add(key)
    # Pools retain older snapshots for the existing explicit assignment history.
    return result,pool,used


def semantic_hash(record):
    """Observe shader meaning while preserving editable node layout separately."""
    graph=validate(record)
    graph['extensions']={}
    graph['material']['custom']={}
    graph['material'].get('properties',{}).pop('preview_render_type',None)
    presentation={'label','location','location_absolute','width','width_hidden','height','dimensions','select',
                  'show_options','show_preview','show_texture','use_custom_color','color'}
    for tree in graph['trees'].values():
        tree['settings']['custom']={}
        for node in tree['nodes']:
            settings=node['settings']
            if 'properties' in settings:
                settings['custom']={};properties=settings['properties']
            else:properties=settings
            for field in presentation:properties.pop(field,None)
            node['extra'].pop('parent',None)
    return digest(graph)
