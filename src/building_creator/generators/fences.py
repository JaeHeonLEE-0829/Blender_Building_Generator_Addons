"""Actual, dimensioned kit geometry in the parcel's local coordinate frame."""
import math
from building_creator.generators.geometry import box,combine,prism
from building_creator.assets.fence_kits import resolve

def integral_footing(bay,span,samples,base,rise,height,material):
    """One extruded structural section from the entry port to the pier's outer face."""
    bottom=min(samples)-.15
    top=max(samples[7:])+height+.06
    # Local X/Z outline, including the pier shoulder and its bevelled cap.
    profile=[(0,bottom),(span,bottom),(span,top-.03),(span-.03,top),
             (bay+.03,top),(bay,top-.03),(bay,base+rise+.16),(0,base+.16)]
    mesh=prism(profile,-.1,.1,material)
    # prism() extrudes along Z. Rotate that axis onto -Y and remove the
    # forthcoming panel tilt so the pier remains upright on sloping ground.
    mesh['vertices']=[[x,-v,z-base-rise*x/bay] for x,z,v in mesh['vertices']]
    return mesh

def geometry(part,samples):
    role=part['role'];L=part['length'];H=part['height'];kit=part['kit'];material='fence_'+kit.lower()+'_'+part['material'].lower();items=[]
    gate=role in ('SWING','SLIDE');base=max(samples) if part['mode']=='STEP' else samples[0];rise=0 if part['mode']=='STEP' else samples[2]-samples[0]
    span=L
    integral=part.get('joint_style')=='INTEGRAL'
    if integral:
        span=math.dist(part['a'],part['b'])
        L=math.dist(part['a'],part['panel_end'])
        if not math.isclose(span-L,.2,rel_tol=0,abs_tol=1e-9) or len(samples)!=14:
            raise ValueError('일체형 지주의 실제 길이 0.2m와 별도 접지 표본이 필요합니다.')
        if part['mode']=='STEP':base=max(samples[:7])
    def cuboid(x0,x1,y0,y1,z0,z1,mat=material):
        items.append(box((x1-x0,y1-y0,z1-z0),((x0+x1)/2,(y0+y1)/2,(z0+z1)/2),mat))
    if role in ('POST','CORNER','END'):
        support=part.get('support_envelope') or samples
        base=min(support)-.15;rise=0
        cuboid(0,L,-.1,.1,0,H+max(support)-min(support)+.15)
        cuboid(-.015,L+.015,-.115,.115,H+max(support)-min(support)+.15,H+max(support)-min(support)+.21)
    elif not gate:
        # A continuous foundation accommodates the small permitted terrain/step
        # variation. It never modifies the terrain or the protected pad.
        if integral:items.append(integral_footing(L,span,samples,base,rise,H,material))
        else:cuboid(0,L,-.1,.1,min(samples)-base-.15,.16)
        if kit=='CONCRETE':
            cuboid(0,L,-.075,.075,.16,H-.06)
            if integral:cuboid(0,L,-.1,.1,H-.06,H)
            else:cuboid(-.015,L+.015,-.1,.1,H-.06,H)
        else:
            depth=.035 if kit=='METAL' else .065
            for z in (.3,H-.15):cuboid(0,L,-depth,depth,z,z+.065)
            count=max(2,math.ceil(L/(.14 if kit=='METAL' else .2)));step=L/count;w=.035 if kit=='METAL' else step*.78
            for i in range(count):
                x=(i+.5)*step;cuboid(x-w/2,x+w/2,-depth,depth,.16,H)
    else:
        base=part['gate']['level'];rise=0;opened=part['gate']['opened']
        # Build each leaf locally, then pose it about its actual hinge. The
        # clearance record reserves the entire motion, including closed pose.
        def leaf(length,origin,angle):
            start=len(items)
            for z in (.12,H-.13):cuboid(0,length,-.045,.045,z,z+.08)
            for x in (0,length-.07):cuboid(x,x+.07,-.045,.045,.12,H)
            for i in range(1,max(2,math.ceil(length/.14))):
                x=i*length/math.ceil(length/.14);cuboid(x,x+.025,-.025,.025,.2,H-.05)
            cuboid(length-.15,length-.08,-.085,-.045,H*.5,H*.5+.18,'fence_metal_dark')
            c,s=math.cos(angle),math.sin(angle)
            for item in items[start:]:
                item['vertices']=[[origin[0]+c*x-s*y,origin[1]+s*x+c*y,z] for x,y,z in item['vertices']]
        inward=part['inward'];u=[(part['b'][i]-part['a'][i])/L for i in (0,1)];sign=1 if -u[1]*inward[0]+u[0]*inward[1]>0 else -1
        if role=='SWING':
            leaf(L/2-.025,(0,0),sign*math.pi/2 if opened else 0)
            leaf(L/2-.025,(L,0),sign*math.pi/2 if opened else math.pi)
        else:
            leaf(L,(L+.15 if opened else 0,sign*.25),0)
            # Guide rail lies in the reserved pocket, with a flush threshold.
            cuboid(0,2*L+.2,sign*.23-.025,sign*.23+.025,-.01,.015,'fence_metal_dark')
    a,b=part['a'],part['b'];ux,uy=(b[0]-a[0])/span,(b[1]-a[1])/span
    def transformed(vertices):return [[a[0]+ux*x-uy*y,a[1]+uy*x+ux*y,base+z+rise*x/L] for x,y,z in vertices]
    if part.get('boundary_clips'):
        from building_creator.generators.solid_clip import clipped
        prepared=[]
        for item in items:
            item={**item,'vertices':transformed(item['vertices'])}
            for clip in part['boundary_clips']:item=clipped(item,clip)
            if item['faces']:prepared.append(item)
        mesh=combine(prepared)
    else:
        mesh=combine(items);mesh['vertices']=transformed(mesh['vertices'])
    design_length=part.get('design_pitch')
    station_scale=part.get('station_scale')
    if gate:
        design_length=part['gate']['width']
        station_scale=max(span,*map(abs,a),*map(abs,b))
    asset=resolve(kit,role,span,H,joint_style=part.get('joint_style','SEPARATE'),
                  design_pitch=design_length,station_scale=station_scale)
    return {**mesh,'kind':'ENV_MESH','boundary_asset':asset,'fence_part':part['part_id'],'boundary_role':role,'gate_clearance':part.get('clearance_polygon'),'support_samples':samples}
