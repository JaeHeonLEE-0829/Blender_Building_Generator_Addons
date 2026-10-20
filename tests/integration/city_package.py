"""Validate the actual ZIP against a saved city, without installing over a user's add-on."""
from pathlib import Path
import sys
import tempfile
import zipfile
import json
import bpy

arguments=sys.argv[sys.argv.index('--')+1:]
archive,project=map(lambda value:Path(value).resolve(),arguments[:2])
with tempfile.TemporaryDirectory(prefix='bc-city-package-') as folder:
    with zipfile.ZipFile(archive) as bundle:
        bundle.extractall(folder)
    sys.path.insert(0,folder)
    import building_creator
    assert Path(building_creator.__file__).resolve().is_relative_to(Path(folder).resolve())
    building_creator.register()
    bpy.ops.wm.open_mainfile(filepath=str(project))
    from building_creator.blender import runtime
    from building_creator.blender.adapters.city import load_city,CityAdapter,roots,source_collection
    from building_creator.blender.adapters.execution import load_blueprint,load_plan
    from building_creator.application.services.city import CityService
    scene=bpy.context.scene
    city=load_city(scene)
    assert city and not city.read_only
    assert CityService(CityAdapter(scene),runtime.diagnostics()).health(city)==[]
    for did in city.data['designs']:
        issues=runtime.service(scene).health(load_blueprint(did),load_plan(did))
        assert issues==[],(did,issues)
    assert len(roots(scene))==len(city.data['placements'])
    assert all(o.instance_collection==source_collection(o['bc_city_design_id']) for o in roots(scene))
    assert not any(o.get('bc_city_preview') for o in bpy.data.objects)
    print(json.dumps({'package_valid':True,'designs':len(city.data['designs']),
                      'placements':len(city.data['placements'])}),flush=True)
    building_creator.unregister()
