"""Detailed, bounded living-prop meshes. Pure meter geometry; no bpy or scene IO."""
from building_creator.assets.living import resolve
from building_creator.generators.geometry import box,tube,combine

def geometry(kind,binding=None,road_sign=None):
    asset=resolve(kind,binding);w,d,h=asset['dimensions'];parts=[];improved=asset['binding']['asset_version']=='1.0.1'
    from building_creator.assets.road_signs import PROFILES as SIGN_PROFILES
    if kind in SIGN_PROFILES:
        from building_creator.generators.road_signs import geometry as sign_geometry
        from building_creator.assets.road_signs import defaults
        # Unplaced asset/studio previews use declared defaults; a realized
        # facility must separately pass its explicit road-sign reference model.
        return {**sign_geometry(kind,road_sign if road_sign is not None else defaults(),mounts=improved),'kind':'ENV_MESH','living_asset':asset,'living_kind':kind,'origin':'GROUND','front':'-Y','up':'Z'}
    from building_creator.assets.utility_poles import PROFILES as POLE_PROFILES
    if kind in POLE_PROFILES:
        from building_creator.generators.utility_poles import geometry as pole_geometry
        return {**pole_geometry(kind,exposed_terminals=asset['binding']['asset_version'] in ('1.0.1','1.0.2'),clear_axis=asset['binding']['asset_version']=='1.0.2'),'kind':'ENV_MESH','living_asset':asset,'living_kind':kind,'origin':'GROUND','front':'-Y','up':'Z'}
    def cuboid(x0,x1,y0,y1,z0,z1,material='facility_body'):
        assert x1>x0 and y1>y0 and z1>z0
        parts.append(box((x1-x0,y1-y0,z1-z0),((x0+x1)/2,(y0+y1)/2,(z0+z1)/2),material))
    def rod(a,b,r=.018,material='facility_metal',sides=12):parts.append(tube([a,b],r,material,sides=sides))
    def feet():
        for x in (-w/2+.085,w/2-.085):
            for y in (-d/2+.085,d/2-.085):cuboid(x-.035,x+.035,y-.035,y+.035,0,.09,'facility_dark')
    if kind.startswith('VENDING_'):
        feet();tone='facility_red' if kind=='VENDING_DRINK' else 'facility_blue'
        cuboid(-w/2,w/2,-d/2,d/2,.08,.15,'facility_dark')
        cuboid(-w/2,w/2,d/2-.055,d/2,.15,h,tone)
        for x in (-w/2,w/2-.055):cuboid(x,x+.055,-d/2,d/2,.15,h,tone)
        cuboid(-w/2,w/2,-d/2,d/2,h-.055,h,tone)
        if improved:
            # Leave a real front collection recess; retain immutable v1 geometry.
            cuboid(-w/2+.055,w/2-.055,-d/2+.17,d/2-.055,.15,.5,tone)
            cuboid(-w/2+.055,-w*.37,-d/2,-d/2+.17,.15,.5,tone)
            cuboid(w*.22,w/2-.055,-d/2,-d/2+.17,.15,.5,tone)
            cuboid(-w*.37,w*.22,-d/2,-d/2+.17,.15,.22,tone)
            cuboid(-w*.37,w*.22,-d/2,-d/2+.17,.455,.5,tone)
        else:cuboid(-w/2+.055,w/2-.055,-d/2,d/2-.055,.15,.5,tone)
        # The collection tray and service hatch are built as recesses bounded
        # by cabinet/frame parts, rather than a single decorated cuboid.
        cuboid(-w*.37,w*.22,-d/2+.01,-d/2+.15,.22,.25,'facility_dark')
        cuboid(-w*.37,w*.22,-d/2+.14,-d/2+.16,.25,.42,'facility_dark')
        cuboid(-w*.37,w*.22,-d/2+.005,-d/2+.04,.42,.455,'facility_metal')
        for i in range(6):
            y=-d/2+.07+i*.065;cuboid(w/2-.058,w/2-.052,y,y+.025,.21,.36,'facility_dark')
        if kind=='VENDING_DRINK':
            cuboid(-.43,.235,-.17,-.14,.51,1.65,'facility_dark')
            cuboid(.25,.445,-d/2+(.025 if improved else 0),-d/2+.11,.5,h-.055,tone)
            for z in (.57,.9,1.23):
                cuboid(-.43,.23,-.37,-.16,z-.025,z,'facility_metal')
                for col,x in enumerate((-.35,-.2,-.05,.1)):
                    rod((x,-.285,z+.015),(x,-.285,z+.19),.037,('facility_red','facility_blue','facility_label')[col%3],16)
                    rod((x,-.285,z+.19),(x,-.285,z+.235),.018,'facility_label',12)
                    cuboid(x-.043,x+.043,-.378,-.369,z-.065,z-.032,'facility_label')
            # A framed clear cover is physically separated from the bottles.
            cuboid(-.44,-.42,-.389,-.365,.5,1.65,'facility_metal');cuboid(.23,.25,-.389,-.365,.5,1.65,'facility_metal')
            cuboid(-.42,.23,-.383,-.38,.52,1.63,'facility_glass')
            cuboid(.285,.41,-.389,-.375,1.25,1.48,'facility_screen')
            for z in (1.10,.98,.86):rod((.34,-.389,z),(.34,-.375,z),.028,'facility_label',16)
            cuboid(.285,.415,-.389,-.375,.64,.73,'facility_dark')
        else:
            cuboid(-w/2+.055,w/2-.055,-d/2,-d/2+.045,.5,.82,tone)
            cuboid(-.29,.1,-.12,-.08,.82,1.25,'facility_dark')
            for x in (-.31,.10):cuboid(x,x+.025,-d/2,-.08,.82,1.27,'facility_metal')
            cuboid(-.31,.125,-d/2,-.08,.79,.825,'facility_metal')
            rod((-.1,-.17,1.18),(-.1,-.17,1.24),.023,'facility_metal',16)
            rod((-.1,-.23,.83),(-.1,-.23,.95),.05,'facility_label',20)
            cuboid(-.34,.34,-d/2+.018,-d/2+.055,1.27,h-.055,tone)
            cuboid(-.26,.10,-d/2,-d/2+.014,1.39,1.57,'facility_screen')
            for z in (1.15,1.02,.89):rod((.25,-d/2,z),(.25,-d/2+.02,z),.026,'facility_label',16)
            cuboid(.18,.32,-d/2,-d/2+.02,.62,.7,'facility_dark')
    elif kind=='BENCH':
        for x in (-.65,.65):
            for y in (-.2,.2):rod((x,y,0),(x,y,.45),.03)
            # The old immutable asset leaves central slats above its low rail.
            # v1.0.1 carries every slat on a full-depth cross rail while retaining
            # the same dimensions, anchors, ports and access clearance.
            rod((x,-.30,.405),(x,.29,.405),.025) if improved else rod((x,-.25,.36),(x,.26,.36),.025)
            rod((x,.25,.36),(x,.25,.93),.025)
            rod((x,-.22,.62),(x,.25,.62),.02)
            rod((x,-.22,.43),(x,-.22,.62),.02)
        for i in range(5):
            y=-.29+i*.11;cuboid(-.9,.9,y,y+.09,.42,.475,'facility_wood')
        for z in (.61,.75,.89):cuboid(-.87,.87,.235,.295,z-.045,z+.045,'facility_wood')
        # Bolt heads are real bounded geometry, not a texture dependency.
        for x in (-.65,.65):
            for z in (.61,.75,.89):rod((x,.23,z),(x,.235,z),.009,'facility_dark',8)
    elif kind=='STREETLIGHT':
        cuboid(-.14,.14,-.14,.14,0,.13,'facility_metal')
        rod((0,0,.13),(0,0,4.7),.055,'facility_metal',16)
        rod((0,0,4.55),(0,-.67,4.98),.035,'facility_metal',16)
        cuboid(-.25,.25,-.9,-.45,4.94,5.12,'facility_metal')
        cuboid(-.22,.22,-.87,-.48,4.92,4.94,'facility_lamp_on')
        cuboid(-.025,.025,-.059,-.053,.3,.65,'facility_dark')
        for x in (-.1,.1):
            for y in (-.1,.1):rod((x,y,.13),(x,y,.15),.012,'facility_dark',8)
    elif kind=='BIN':
        cuboid(-.25,.25,-.25,.25,0,.06,'facility_dark')
        cuboid(-.25,-.215,-.25,.25,.06,.89,'facility_metal');cuboid(.215,.25,-.25,.25,.06,.89,'facility_metal')
        cuboid(-.215,.215,.215,.25,.06,.89,'facility_metal')
        cuboid(-.215,.215,-.25,-.215,.06,.59,'facility_body')
        cuboid(-.215,.215,-.25,-.215,.78,.89,'facility_body')
        cuboid(-.215,.215,-.21,.215,.06,.09,'facility_dark')
        cuboid(-.215,.215,.18,.21,.59,.78,'facility_dark')
        cuboid(-.275,.275,-.275,.275,.89,.95,'facility_metal')
        cuboid(-.17,.17,-.267,-.25,.58,.605,'facility_metal')
        cuboid(-.11,.11,-.26,-.251,.34,.47,'facility_label')
        # A rear service door, hinges and latch let this remain a usable prop
        # when viewed from the back as well as the public opening.
        cuboid(-.19,.19,.25,.258,.11,.81,'facility_body')
        for z in (.23,.69):cuboid(-.205,-.18,.258,.272,z-.045,z+.045,'facility_dark')
        cuboid(.125,.15,.258,.273,.40,.53,'facility_metal')
    value=combine(parts)
    return {**value,'kind':'ENV_MESH','living_asset':asset,'living_kind':kind,'origin':'GROUND','front':'-Y','up':'Z'}

def support(value):
    """The existing owned support shell, independent of its facility body."""
    z=value['position'][2]
    vertices=[];faces=[];indices={};edges={}
    def vertex(v):
        key=tuple(round(n,10) for n in v)
        if key not in indices:indices[key]=len(vertices);vertices.append(v)
        return indices[key]
    for triangle in value['support']:
        top=[vertex([a,b,z]) for a,b,h in triangle];bottom=[vertex([a,b,h-.01]) for a,b,h in triangle];faces.extend([top,list(reversed(bottom))])
        for a,b,lo,hi in zip(top,top[1:]+top[:1],bottom,bottom[1:]+bottom[:1]):edges.setdefault(tuple(sorted((a,b))),[]).append([a,lo,hi,b])
    faces.extend(v[0] for v in edges.values() if len(v)==1)
    return {**combine([{'vertices':vertices,'faces':faces,'material':'facility_plinth'}]),'kind':'ENV_MESH','facility_id':value['facility_id'],'support_hash':value['support_hash']}


def instance(value):
    """A real prop and shallow support shell, kept as one stable plan component."""
    import math
    body=geometry(value['asset_kind'],value['asset_binding'],value.get('road_sign'))
    if value['asset_kind']=='STREETLIGHT' and (not value['lighting']['enabled'] or value['lighting']['energy']==0):body['materials']=['facility_lamp_off' if m=='facility_lamp_on' else m for m in body['materials']]
    x,y,z=value['position'];c,s=math.cos(value['yaw']),math.sin(value['yaw'])
    body['vertices']=[[x+c*a-s*b,y+s*a+c*b,z+h] for a,b,h in body['vertices']]
    return {**combine([body,support(value)]),'kind':'ENV_MESH','facility_id':value['facility_id'],'living_asset':body['living_asset'],'living_kind':value['asset_kind'],'support_hash':value['support_hash']}


def light(value):
    """One native light plan, derived from the same facility and Asset anchor."""
    import math
    if value.get('asset_copy'):
        from building_creator.application.commands.facility_asset_candidates import candidate
        projected=candidate(value['asset_copy'],value['asset_kind'])
        emitter=next(a for a in projected['anchors'] if a['role']=='LIGHT.EMITTER')
        # Preserve the existing facility's native light type/size and use only
        # the explicitly selected Asset emitter anchor for its new location.
        descriptor={'type':'AREA','size':.45,'position':emitter['transform']['position']}
    else:descriptor=resolve(value['asset_kind'],value['asset_binding'])['light']
    c,s=math.cos(value['yaw']),math.sin(value['yaw']);a,b,h=descriptor['position'];x,y,z=value['position'];v=value['lighting']
    return {'kind':'ENV_LIGHT','facility_id':value['facility_id'],'light_type':descriptor['type'],'position':[x+c*a-s*b,y+s*a+c*b,z+h],'yaw':value['yaw'],'energy':v['energy'] if v['enabled'] else 0.,'color':list(v['color']),'size':descriptor['size']}
