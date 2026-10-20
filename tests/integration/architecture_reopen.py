"""Verify saved kit designs in a fresh Blender and exercise global undo/redo."""
from pathlib import Path
import sys
import json
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src'))
import bpy
import building_creator
from building_creator.blender import runtime
from building_creator.blender.adapters.execution import load_blueprint,load_plan,BlenderExecutionAdapter

out=Path(sys.argv[sys.argv.index('--')+1]).resolve()
report={'passed':False}
try:
    building_creator.register()
    manifest=json.loads((out/'report.json').read_text(encoding='utf-8'))
    bpy.ops.wm.open_mainfile(filepath=str(out/'architecture-gallery.blend'))
    for bid,expected in manifest['saved_hashes'].items():
        bp=load_blueprint(bid);plan=load_plan(bid)
        assert bp.hash==expected
        scene=next(s for s in bpy.data.scenes if any(o.get('bc_building_id')==bid for o in s.objects))
        issues=runtime.service(scene).health(bp,plan)
        assert issues==[],(scene.name,issues)
    report['saved_designs_verified']=len(manifest['saved_hashes'])
    bid=manifest['benchmark_building_id']
    bp=load_blueprint(bid);plan=load_plan(bid)
    scene=next(s for s in bpy.data.scenes if any(o.get('bc_building_id')==bid for o in s.objects))
    scene_name=scene.name;bpy.context.window.scene=scene
    before=bp.hash
    bpy.context.preferences.edit.use_global_undo=True
    bpy.ops.ed.undo_push(message='Architecture before change')
    with runtime.MutationGuard():
        bp,plan,_=runtime.service(scene).generate(bp.edited(lambda d:d['parameters'].update({
            'material.color':[.18,.27,.36,1]})),plan)
    after=bp.hash
    bpy.ops.ed.undo_push(message='Architecture after change')
    assert bpy.ops.ed.undo()=={'FINISHED'}
    assert load_blueprint(bid).hash==before
    scene=bpy.data.scenes[scene_name]
    assert runtime.service(scene).health(load_blueprint(bid),load_plan(bid))==[]
    assert bpy.ops.ed.redo()=={'FINISHED'}
    assert load_blueprint(bid).hash==after
    scene=bpy.data.scenes[scene_name]
    assert runtime.service(scene).health(load_blueprint(bid),load_plan(bid))==[]
    report['undo_redo_verified']=True
    report['passed']=True
except Exception:
    import traceback
    report['error']=traceback.format_exc()
finally:
    (out/'reopen-report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report))
    building_creator.unregister()
if not report['passed']:raise SystemExit(1)
