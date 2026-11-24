"""Transient ownership of native render windows, never document authority."""
import bpy

_windows={}


def _temporary(window):
    return window.screen.is_temporary and bool(window.screen.areas) and all(area.type=='IMAGE_EDITOR' for area in window.screen.areas)


def _live(entry,*,image=True):
    try:
        wm=entry['manager'];window=entry['window'];screen=entry['screen']
        if not any(current==window for current in wm.windows) or window.screen!=screen or window.scene!=entry['result'] or not _temporary(window):return False
        if image:
            display=entry.get('display')
            if display:
                from building_creator.blender.compositor_viewer_png import exact
                if not exact(display) or any(area.spaces.active.image!=display['image'] for area in screen.areas):return False
            elif any(area.spaces.active.image is None or area.spaces.active.image.type!='RENDER_RESULT' for area in screen.areas):return False
        return True
    except ReferenceError:return False


def _native_render(result):
    return bpy.ops.render.render('INVOKE_DEFAULT',write_still=False,scene=result.name)


def invoke(context,source,result):
    """Match native window/scene/view-layer context, then restore the window.

    Merely overriding context.scene while the native window still displays a
    different Scene can crash Blender's base/depsgraph evaluation in WINDOW.
    Only windows actually created/reused by this call acquire a viewer lease.
    """
    window=context.window
    if window is None or window.scene!=source:raise ValueError('렌더할 원본 장면의 실제 창을 명시하세요.')
    for pointer,entry in list(_windows.items()):
        if entry.get('display') and not _live(entry):
            from building_creator.blender.compositor_viewer_png import release
            release(entry)
        if not _live(entry,image=False):_windows.pop(pointer,None)
    if any(_live(entry,image=False) and entry['source']==source and entry.get('display') for entry in _windows.values()):raise ValueError('출력 색 PNG 미리보기 창을 닫은 뒤 다시 렌더하세요. 기존 이미지와 원본은 유지합니다.')
    manager=context.window_manager;before={w.as_pointer() for w in manager.windows};previous=window.scene;layer=window.view_layer
    reusable={key for key,entry in _windows.items() if _live(entry) and entry['source']==source}
    try:
        window.scene=result
        window.view_layer=result.view_layers[0]
        # Explicit scene/view_layer overrides survive a native render-window
        # switch and can leave Blender evaluating bases from another Scene.
        # Resolve both through the real window instead; reject shadowed API
        # contexts before entering the native renderer.
        with context.temp_override(window=window):
            if bpy.context.scene!=result or bpy.context.view_layer!=result.view_layers[0]:raise ValueError('Scene/ViewLayer 문맥 덮어쓰기 없이 실제 원본 창에서 렌더하세요.')
            status=_native_render(result)
    finally:
        window.scene=previous;window.view_layer=layer
        for current in manager.windows:
            pointer=current.as_pointer()
            if current!=window and current.scene==result and _temporary(current) and (pointer not in before or pointer in reusable):
                previous_entry=_windows.get(pointer)
                if previous_entry:
                    from building_creator.blender.compositor_viewer_png import release
                    release(previous_entry)
                _windows[pointer]={'manager':manager,'window':current,'screen':current.screen,'source':source,'result':result}
    if status not in ({'RUNNING_MODAL'},{'FINISHED'}):raise ValueError('독립 결과의 실제 렌더가 시작되지 않았습니다.')
    return status


def authorized_users(result):
    """Allow exact native viewer references, not arbitrary WindowManager users.

    ID.user_of_id counts every native/custom/RNA link, including extra authored
    pointers. The total must equal the explicitly leased render-window links.
    Graph, colors, unknown properties and all other users stay fully observed.
    """
    by_manager={}
    for entry in _windows.values():
        if _live(entry) and entry['result']==result:
            manager=entry['manager'];by_manager[manager]=by_manager.get(manager,0)+1
    return {manager for manager,count in by_manager.items() if manager.user_of_id(result)==count}


def close_owned(source):
    """Close only unchanged leased Render Result windows before rollback.

    Modified/reassigned windows and extra authored references remain protected;
    existing recovery/reconciliation handles them without guessing ownership.
    """
    if bpy.app.is_job_running('RENDER') and any(_live(entry,image=False) and entry['source']==source for entry in _windows.values()):raise ValueError('결과 창의 렌더가 끝난 뒤 취소·변경하세요.')
    entries=[entry for entry in _windows.values() if _live(entry) and entry['source']==source and entry['manager'] in authorized_users(entry['result'])]
    for entry in entries:
        window=entry['window'];pointer=window.as_pointer()
        display=entry.get('display');spaces=[area.spaces.active for area in entry['screen'].areas] if display else []
        # Release our exact display users before native temporary-screen
        # disposal; that disposal may defer its Image-user updates.
        for space in spaces:space.image=None
        try:
            with bpy.context.temp_override(window=window):status=bpy.ops.wm.window_close()
            if status!={'FINISHED'}:raise ValueError('이 작업의 결과 창을 먼저 닫으세요.')
        except BaseException:
            for space in spaces:space.image=display['image']
            raise
        from building_creator.blender.compositor_viewer_png import release
        release(entry)
        _windows.pop(pointer,None)
    for pointer,entry in list(_windows.items()):
        if entry.get('display') and not _live(entry):
            from building_creator.blender.compositor_viewer_png import release
            release(entry)
        if not _live(entry,image=False):_windows.pop(pointer,None)


def show_png(source):
    """Explicit display conversion of the existing render; no new 3D render."""
    from building_creator.blender import compositor_output
    result=compositor_output.target(source)
    if bpy.app.is_job_running('RENDER'):raise ValueError('현재 렌더가 끝난 뒤 PNG 색 미리보기를 여세요.')
    entries=[entry for entry in _windows.values() if _live(entry) and entry['source']==source and entry['result']==result]
    if not entries or any(entry['manager'] not in authorized_users(result) for entry in entries):raise ValueError('이 작업의 변경 없는 독립 결과 창을 먼저 렌더하세요.')
    entry=entries[-1]
    if entry.get('display'):return entry['display']
    from building_creator.blender.compositor_viewer_png import prepare,release
    record=prepare(result);entry['display']=record
    try:
        for area in entry['screen'].areas:area.spaces.active.image=record['image'];area.tag_redraw()
        return record
    except BaseException:
        for area in entry['screen'].areas:
            if area.spaces.active.image==record['image']:area.spaces.active.image=bpy.data.images.get('Render Result')
        release(entry);entry.pop('display',None);raise


def close_all():
    sources={entry['source'] for entry in _windows.values() if _live(entry)}
    for source in sources:close_owned(source)
    for key,entry in list(_windows.items()):
        if not _live(entry,image=False):_windows.pop(key,None)
