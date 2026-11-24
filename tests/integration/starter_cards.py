"""Build the bundled recipe thumbnails with the actual Blueprint generator."""
from pathlib import Path
import sys,json,hashlib
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'src'))
import bpy
from building_creator.profiles.environment_starters import RECIPES,blueprint
from building_creator.application.services.building import BuildingService
from building_creator.application.services.diagnostics import Diagnostics
from building_creator.blender.adapters.execution import BlenderExecutionAdapter
from building_creator.blender.thumbnail_worker import render
OUT=ROOT/'src/building_creator/resources/environments'
report=[]
for key,label,*_ in RECIPES:
    scene=bpy.data.scenes.new('Starter '+key);bpy.context.window.scene=scene
    bp=blueprint(key);BuildingService(BlenderExecutionAdapter(scene),Diagnostics()).generate(bp)
    path=OUT/(key+'.png');render(scene,list(scene.objects),path,size=320)
    report.append({'recipe':key,'blueprint_parameters':bp.to_dict()['parameters'],
                   'file':path.name,'sha256':hashlib.sha256(path.read_bytes()).hexdigest()})
(OUT/'starter-provenance.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
