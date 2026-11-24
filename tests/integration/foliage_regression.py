"""Pure archived Blueprint/plan fixtures, then current regeneration comparison.

Run once per archived source: python foliage_regression.py SOURCE OUTPUT STYLE
Run current verification: python foliage_regression.py --verify OUTPUT...
"""
from pathlib import Path
import sys,json,hashlib,importlib.util,inspect
ROOT=Path(__file__).resolve().parents[2]
if sys.argv[1]=='--verify':
    files=sys.argv[2:];destination=ROOT/'.local/environment-v1/foliage-regression.json'
    if '--output' in files:
        index=files.index('--output');destination=Path(files[index+1]);del files[index:index+2]
    sys.path.insert(0,str(ROOT/'src'))
    from building_creator.core.blueprint.model import BuildingBlueprint
    from building_creator.core.contracts.generation import GenerationPlan,PlannedComponent
    from building_creator.application.services.building import BuildingService
    from building_creator.application.services.diagnostics import Diagnostics
    from building_creator.core.values import digest
    report=[]
    for file in files:
        value=json.loads(Path(file).read_text(encoding='utf8'));bp=BuildingBlueprint(value['blueprint'])
        old=GenerationPlan(bp.building_id,value['input_hash'],tuple(PlannedComponent(*c) for c in value['components']))
        target,plan,_=BuildingService(None,Diagnostics()).prepare(bp,old)
        before={c.component_id:c.payload for c in old.components if c.payload['component']['component_type']=='VEGETATION'}
        after={c.component_id:c.payload for c in plan.components if c.payload['component']['component_type']=='VEGETATION'}
        row={'source':value['source'],'source_hash':value['source_hash'],'style':value['style'],
             'plant_count':len(before),'same_plant_ids':set(before)==set(after),
             'same_plant_geometry':{k:digest(v['geometry']) for k,v in before.items()}=={k:digest(v['geometry']) for k,v in after.items()},
             'same_plant_transforms':{k:v['component']['transform'] for k,v in before.items()}=={k:v['component']['transform'] for k,v in after.items()},
             'style_retained':target.to_dict()['parameters']['vegetation.style']==value['style']}
        report.append(row)
    destination.write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2))
    assert all(row[k] for row in report for k in ('same_plant_ids','same_plant_geometry','same_plant_transforms','style_retained'))
else:
    source,out,style=Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3]
    spec=importlib.util.spec_from_file_location('building_creator',source/'__init__.py',submodule_search_locations=[str(source)])
    module=importlib.util.module_from_spec(spec);sys.modules['building_creator']=module;spec.loader.exec_module(module)
    from building_creator.profiles.authoring import create_blueprint
    from building_creator.application.services.building import BuildingService
    from building_creator.application.services.diagnostics import Diagnostics
    bp=create_blueprint('HOUSE',seed=77,building_id='bldg_64482ef6-e080-4910-af8b-a2e1bb89a978',
                        parameters={'vegetation.style':style,'vegetation.count':9,'vegetation.palette':'GARDEN'})
    bp,plan,_=BuildingService(None,Diagnostics()).prepare(bp)
    value={'source':str(source),'source_hash':hashlib.sha256((source/'generators/vegetation/urban.py').read_bytes()).hexdigest(),
           'style':style,'blueprint':bp.to_dict(),'input_hash':plan.input_hash,
           'components':[(c.component_id,c.payload_json) for c in plan.components]}
    out.write_text(json.dumps(value,indent=1),encoding='utf8')
