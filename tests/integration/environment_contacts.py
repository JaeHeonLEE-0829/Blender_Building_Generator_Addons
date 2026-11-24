"""Read a saved slice in a fresh process and verify rendered surface contacts."""
from pathlib import Path
import sys,json,math
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'src'))
import bpy,building_creator
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter
from building_creator.blender.adapters.city import load_city
from building_creator.blender.city_catalog import design_shapes
from building_creator.core.city import corners
from building_creator.validation.reconciliation import reconcile
from building_creator.generators.environment import EnvironmentGenerator
from building_creator.blender.adapters.scene_look import load_look,SceneLookAdapter
OUT=ROOT/(sys.argv[sys.argv.index('--')+1] if '--' in sys.argv else '.local/environment-v1/renders')
building_creator.register();scene=next(s for s in bpy.data.scenes if s.get('bc_environment_document'));bpy.context.window.scene=scene
env=load_environment(scene);plan=load_environment_plan(scene)
report={'environment_hash':env.hash,'issues':reconcile(plan,EnvironmentAdapter(scene).bindings(env.building_id))}
assert not report['issues']
assert plan.hash==EnvironmentGenerator().generate(env).hash,'Regeneration changed saved design'
look=load_look(scene);assert not reconcile(look.plan(),SceneLookAdapter(scene).bindings(look.building_id))
vertices=[];faces=[]
for obj in scene.objects:
    if obj.get('bc_environment_component') and plan.by_id[obj['bc_environment_component']].payload['component']['semantic'].startswith('terrain:'):
        offset=len(vertices);vertices.extend([obj.matrix_world@v.co for v in obj.data.vertices])
        faces.extend([[v+offset for v in p.vertices] for p in obj.data.polygons])
tree=BVHTree.FromPolygons(vertices,faces)
def height(x,y):
    hit,*_=tree.ray_cast(Vector((x,y,100)),Vector((0,0,-1)),200)
    assert hit is not None,(x,y)
    return hit.z
contacts=[]
for c in plan.components:
    g=c.payload['geometry']
    if g['kind']=='ENV_SCATTER':
        contacts.extend(abs(p[2]-height(*p[:2])) for group in g['groups'].values() for p in group)
report['plants']={'samples':len(contacts),'max_gap_m':max(contacts)}
road_errors=[]
for road in env.data['roads'].values():
    for a,b in zip(road['points'],road['points'][1:]):
        length=math.dist(a[:2],b[:2]);normal=[-(b[1]-a[1])/length,(b[0]-a[0])/length]
        half=road['width']/2;walk=road.get('sidewalk',0)
        for i in range(1,101):
            t=(i-.5)/100;q=[a[k]+(b[k]-a[k])*t for k in range(3)]
            for offset in (-half-walk+.05,-half-.05,-half+.05,0,half-.05,half+.05,half+walk-.05):
                surface=q[2]+(.15 if abs(offset)>half else 0)
                road_errors.append(height(q[0]+normal[0]*offset,q[1]+normal[1]*offset)-surface)
report['road']={'samples':len(road_errors),'max_terrain_penetration_m':max(road_errors)}
access_errors=[];floating=[]
for sid,site in env.data['sites'].items():
    geometry=next(c.payload['geometry'] for c in plan.components if c.payload['component']['semantic']=='site:'+sid)
    slab=BVHTree.FromPolygons([Vector(v) for v in geometry['vertices']],geometry['faces'])
    for a,b in zip(site.get('access',[]),site.get('access',[])[1:]):
        length=math.dist(a[:2],b[:2]);normal=[-(b[1]-a[1])/length,(b[0]-a[0])/length]
        for i in range(1,40):
            t=(i-.5)/40;q=[a[k]+(b[k]-a[k])*t for k in range(3)]
            for offset in (-.75,0,.75):
                x,y=q[0]+normal[0]*offset,q[1]+normal[1]*offset;ground=height(x,y)
                top,*_=slab.ray_cast(Vector((x,y,100)),Vector((0,0,-1)),200)
                bottom,*_=slab.ray_cast(Vector((x,y,-100)),Vector((0,0,1)),200)
                assert top is not None and bottom is not None
                access_errors.append(ground-top.z);floating.append(bottom.z-ground)
report['access']={'samples':len(access_errors),'max_terrain_penetration_m':max(access_errors),'max_gap_under_slab_m':max(floating)}
building_errors=[];city=load_city(scene);shapes=design_shapes(scene)
for p in city.data['placements'].values():
    # Foundation edge is inside the protected 3m margin, including the corners.
    for x,y,z in corners({**p,'clearance':0},shapes[p['design_id']],extra=-.05):building_errors.append(abs(height(x,y)-z))
report['buildings']={'samples':len(building_errors),'max_ground_level_error_m':max(building_errors)}
(OUT/'contacts.json').write_text(json.dumps(report,indent=2));print(json.dumps(report),flush=True)
assert max(contacts)<.0001 and max(building_errors)<.01
assert max(road_errors)<.01 and max(access_errors)<.01 and max(floating)<.001
building_creator.unregister()
