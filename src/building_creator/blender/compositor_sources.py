"""Native instance/GN dependency closure for explicit compositor inputs.

Follow actual ID pointers, never names or proximity. Keeping original Objects
in the private snapshot preserves instance seeds, render geometry and shading.
"""
import bpy


def modifier_values(modifier):
    try:return dict(modifier.items())
    except TypeError as exc:
        # Native modifiers with no custom/input storage (e.g. a geometry-only
        # group) expose items() but explicitly report no IDProperty support.
        # This is an empty native storage, not a skipped observation failure.
        if "this type doesn't support IDProperties" not in str(exc):raise
        return {}


def dependencies(objects):
    result=set();trees=set()
    def resource(value):
        if isinstance(value,bpy.types.Object):visit(value)
        elif isinstance(value,bpy.types.Collection):
            for obj in value.all_objects:visit(obj)
    def tree(group):
        if group is None or group.as_pointer() in trees:return
        trees.add(group.as_pointer())
        for node in group.nodes:
            for socket in (*node.inputs,*node.outputs):
                if hasattr(socket,'default_value'):resource(socket.default_value)
            for r in node.bl_rna.properties:
                if r.identifier!='rna_type' and r.type=='POINTER':resource(getattr(node,r.identifier,None))
            tree(getattr(node,'node_tree',None))
    def visit(obj):
        if obj in result:return
        result.add(obj)
        if obj.instance_type not in ('NONE','COLLECTION'):raise ValueError('정점/면 인스턴스의 분리 소속은 후속 검증입니다: '+obj.name)
        if obj.instance_type=='COLLECTION':
            if obj.instance_collection is None:raise ValueError('실제 인스턴스 컬렉션 참조가 끊어졌습니다: '+obj.name)
            resource(obj.instance_collection)
        for modifier in obj.modifiers:
            if modifier.type=='NODES':
                tree(modifier.node_group)
                for value in modifier_values(modifier).values():resource(value)
    for obj in objects:visit(obj)
    return result


def material_references(objects):
    """Actual materials supplied by object slots and Geometry Nodes inputs."""
    mats=set();seen=set()
    def material(value):
        if isinstance(value,bpy.types.Material):mats.add(value)
    def tree(group):
        if group is None or group.as_pointer() in seen:return
        seen.add(group.as_pointer())
        for node in group.nodes:
            for socket in (*node.inputs,*node.outputs):
                if hasattr(socket,'default_value'):material(socket.default_value)
            for r in node.bl_rna.properties:
                if r.identifier!='rna_type' and r.type=='POINTER':material(getattr(node,r.identifier,None))
            tree(getattr(node,'node_tree',None))
    for obj in objects:
        for slot in obj.material_slots:material(slot.material)
        for modifier in obj.modifiers:
            if modifier.type=='NODES':
                tree(modifier.node_group)
                for value in modifier_values(modifier).values():material(value)
    return mats


def probe_geometry_nodes(group,material,cache=None):
    """Copy native GN declarations, changing only actual Material pointers."""
    cache={} if cache is None else cache
    if group is None:return None
    key=group.as_pointer()
    if key in cache:return cache[key]
    copy=group.copy();cache[key]=copy
    for node in copy.nodes:
        for socket in (*node.inputs,*node.outputs):
            if hasattr(socket,'default_value') and isinstance(socket.default_value,bpy.types.Material):socket.default_value=material(socket.default_value)
        for r in node.bl_rna.properties:
            if r.identifier=='rna_type' or r.type!='POINTER' or r.is_readonly:continue
            value=getattr(node,r.identifier,None)
            if isinstance(value,bpy.types.Material):setattr(node,r.identifier,material(value))
        nested=getattr(node,'node_tree',None)
        if nested and nested.bl_idname=='GeometryNodeTree':node.node_tree=probe_geometry_nodes(nested,material,cache)
    return copy


def mute_emission_materials(materials):
    """Private probe copies: remove radiance without changing shader coverage.

    Transparent/opaque closures, volume density/color and all non-emission
    links remain exact. Never mutate a shared original shader group. Return
    the changed input list as observational worker cost/provenance data.
    """
    sockets={'ShaderNodeEmission':('Strength',),'ShaderNodeBackground':('Strength',),
             'ShaderNodeBsdfPrincipled':('Emission Strength',),
             'ShaderNodeVolumePrincipled':('Emission Strength','Blackbody Intensity')}
    selected={};records=[]
    def inspect(tree,seen):
        if tree is None or tree.as_pointer() in seen:return False
        seen.add(tree.as_pointer());found=False
        for node in tree.nodes:
            if node.bl_idname=='ShaderNodeScript':raise ValueError('OSL 방출의 정확한 투과/발광 분리는 제공자 검증이 필요합니다.')
            for name in sockets.get(node.bl_idname,()):
                port=node.inputs.get(name)
                if port is None:raise ValueError('방출 입력 형식이 변경됐습니다: '+node.bl_idname+' / '+name)
                found=found or port.is_linked or port.default_value!=0.
            if getattr(node,'node_tree',None):found=inspect(node.node_tree,seen) or found
        return found
    for material in materials:
        if material.use_nodes and inspect(material.node_tree,set()):selected[material]=material.copy()
    memo={}
    def mute(tree,path):
        for node in tree.nodes:
            nested=getattr(node,'node_tree',None)
            if nested:
                if nested.as_pointer() not in memo:
                    memo[nested.as_pointer()]=nested.copy();mute(memo[nested.as_pointer()],path+'/'+node.name)
                node.node_tree=memo[nested.as_pointer()]
            for name in sockets.get(node.bl_idname,()):
                port=node.inputs[name]
                if port.is_linked or port.default_value!=0.:
                    records.append({'shader_path':path+'/'+node.name,'input':name,'linked':port.is_linked})
                    for link in list(port.links):tree.links.remove(link)
                    port.default_value=0.
    for original,copy in selected.items():mute(copy.node_tree,original.name_full)
    return selected,records
