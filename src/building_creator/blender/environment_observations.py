"""Pure verification records with dependency-driven invalidation.

No Blender object references are retained. Unrecognized lifecycle boundaries clear
all records; known Undo restores are reconciled by their transaction ID scopes.
"""
_verified={}
_users={}
_headers={}
_scene_epoch=0
_adapter_apply_depth=0
metrics={'read':0,'reused':0}
invalidations=[]

def scene_epoch():
    return _scene_epoch

def bump_scene_epoch():
    global _scene_epoch
    _scene_epoch+=1

def begin_adapter_apply():
    global _adapter_apply_depth
    _adapter_apply_depth+=1

def end_adapter_apply():
    global _adapter_apply_depth
    _adapter_apply_depth=max(0,_adapter_apply_depth-1)

def clear():
    _verified.clear();_users.clear();_headers.clear()
    bump_scene_epoch()

def header(value):
    import bpy
    if isinstance(value,bpy.types.Collection):return tuple(o.session_uid for o in value.objects)
    if isinstance(value,bpy.types.NodeTree):
        from building_creator.blender.observation import node_signature
        return node_signature(value,{})
    if isinstance(value,bpy.types.Object):
        from building_creator.blender.observation import semantic_values
        return (value.data.session_uid if value.data else None,
                tuple(map(tuple,value.matrix_world)),value.hide_render,value.hide_viewport,
                [(m.type,semantic_values(m),m.node_group.session_uid if getattr(m,'node_group',None) else None) for m in value.modifiers])
    return None

def invalidate(owner,cid):
    _verified.pop((owner,cid),None)

def observe(owner,obj,actual):
    metrics['read']+=1
    cid=obj.get('bc_environment_component');expected=obj.get('bc_environment_realized')
    if cid and actual==expected:
        if len(_verified)>50000:clear()
        _verified[(owner,cid)]=expected
        resources=[obj,obj.data,*getattr(obj.data,'materials',())]
        if getattr(obj.data,'node_tree',None):resources.append(obj.data.node_tree)
        for modifier in obj.modifiers:
            group=getattr(modifier,'node_group',None)
            if group:
                resources.append(group)
                for node in group.nodes:
                    for socket in node.inputs:
                        resource=getattr(socket,'default_value',None)
                        if hasattr(resource,'session_uid'):
                            resources.append(resource)
                            if getattr(resource,'data',None):
                                resources.append(resource.data)
                                resources.extend(getattr(resource.data,'materials',()))
                            if hasattr(resource,'objects'):
                                for child in resource.objects:
                                    resources.append(child)
                                    if child.data:
                                        resources.append(child.data)
                                        resources.extend(getattr(child.data,'materials',()))
        for resource in resources:
            if resource:
                _users.setdefault(resource.session_uid,set()).add((owner,cid))
                if resource.session_uid not in _headers:_headers[resource.session_uid]=header(resource)
    else:invalidate(owner,cid)

def trusted(owner,obj):
    cid=obj.get('bc_environment_component')
    result=bool(cid) and _verified.get((owner,cid))==obj.get('bc_environment_realized')
    if result:metrics['reused']+=1
    return result

def updates(graph):
    if _adapter_apply_depth==0 and len(graph.updates)>0:
        bump_scene_epoch()
    for update in graph.updates:
        before=len(_verified)
        value=update.id.original
        if value.session_uid not in _users and not value.get('bc_environment_id'):continue
        state=header(value)
        if state is not None:
            previous=_headers.get(value.session_uid)
            _headers[value.session_uid]=state
            if previous==state:continue
        if value.get('bc_environment_id') and value.get('bc_environment_component'):
            invalidate(value['bc_environment_id'],value['bc_environment_component'])
        for owner,cid in _users.get(value.session_uid,()):invalidate(owner,cid)
        removed=before-len(_verified)
        if removed>20:
            invalidations.append((value.bl_rna.identifier,removed))
            del invalidations[:-10]
