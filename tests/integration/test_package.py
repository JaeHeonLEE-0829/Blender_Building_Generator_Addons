"""Install-layout smoke test: runtime schemas must ship without repository imports."""
from pathlib import Path
import sys
import tempfile
import zipfile
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'tools'))
from package_addon import package
with tempfile.TemporaryDirectory() as folder:
    archive=package(Path(folder)/'addon.zip')
    with zipfile.ZipFile(archive) as bundle:
        bundle.extractall(Path(folder)/'installed')
    sys.path.insert(0,str(Path(folder)/'installed'))
    import building_creator
    building_creator.register()
    from building_creator.profiles.authoring import create_blueprint
    from building_creator.blender.runtime import service
    bp,plan,receipt=service().generate(create_blueprint('HOUSE',parameters={
        'building.floor_count':1,'facade.bays':1,'vegetation.count':0}))
    assert not service().health(bp,plan)
    building_creator.unregister()
    print('Packaged add-on register/generate/reconcile/unregister passed')
