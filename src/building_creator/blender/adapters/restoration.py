"""Avoid RNA writes when restoring an exactly unchanged value."""

def value(item):
    if hasattr(item,'to_dict'):return value(item.to_dict())
    if hasattr(item,'to_list'):return value(item.to_list())
    if isinstance(item,dict):return {key:value(v) for key,v in item.items()}
    if isinstance(item,list):return [value(v) for v in item]
    if isinstance(item,tuple):return tuple(value(v) for v in item)
    return item


class ObjectState:
    """Adapter write set, without allocating a Blender ID or copying geometry.

    Meshes and instance collections stay live until commit: these adapters use
    copy-on-write data and defer deletion. Python references are sufficient for
    rollback; creating/removing backup Object IDs forces unrelated depsgraph work.
    """
    def __init__(self,obj):
        self._properties={k:value(v) for k,v in obj.items()}
        self.data=obj.data
        self.matrix_world=obj.matrix_world.copy()
        self.rotation_mode=obj.rotation_mode
        for name in ('location','rotation_euler','rotation_quaternion','rotation_axis_angle','scale',
                     'lock_rotation','lock_scale'):
            setattr(self,name,tuple(getattr(obj,name)))
        self.instance_type=obj.instance_type
        self.instance_collection=obj.instance_collection
        self.empty_display_size=obj.empty_display_size
        self.modifiers=tuple((m.type,m.node_group if m.type=='NODES' else None) for m in obj.modifiers)

    def keys(self):return self._properties.keys()
    def __contains__(self,key):return key in self._properties
    def __getitem__(self,key):return self._properties[key]


def properties(target,backup):
    writes=0
    for key in list(target.keys()):
        if key not in backup:del target[key];writes+=1
    for key in backup.keys():
        if key not in target or value(target[key])!=value(backup[key]):
            target[key]=backup[key];writes+=1
    return writes


def scene_property(scene,key,previous):
    if previous is None:
        if key in scene:del scene[key];return 1
    elif key not in scene or value(scene[key])!=value(previous):
        scene[key]=previous;return 1
    return 0


def transform(target,backup):
    # matrix_world can lag unapplied local RNA transforms until evaluation.
    names=('location','rotation_euler','rotation_quaternion','rotation_axis_angle','scale')
    changed=target.rotation_mode!=backup.rotation_mode or any(tuple(getattr(target,k))!=tuple(getattr(backup,k)) for k in names)
    if changed or target.matrix_world!=backup.matrix_world:
        target.rotation_mode=backup.rotation_mode
        target.matrix_world=backup.matrix_world
        return 1
    return 0
