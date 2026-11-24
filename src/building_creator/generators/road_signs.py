"""Bounded meter meshes, including actual pole, plate, border and readable marks."""
import math
from building_creator.assets.road_signs import PROFILES,parameters
from building_creator.generators.geometry import box,tube,combine

def geometry(kind,value,*,mounts=False):
    value=parameters(value);w,d,h=PROFILES[kind]['dimensions'];parts=[]
    parts.append(box((.28,.28,.08),(0,0,.04),'facility_metal'));parts.append(tube([[0,.04,.08],[0,.04,3.30]],.035,'facility_metal',sides=16))
    for x in (-.09,.09):
        for y in (-.09,.09):parts.append(tube([[x,y,.08],[x,y,.095]],.012,'facility_dark',sides=8))
    if mounts:
        # Two bounded straps overlap the plate's back at Y=-.035 and the
        # actual pole (Y=.005..075). Exact 1.0.0 geometry remains unchanged.
        for z in (2.74,3.20):
            parts.append(box((.16,.12,.055),(0,.02,z),'facility_metal'))
            for x in (-.055,.055):parts.append(tube([[x,.077,z],[x,.102,z]],.009,'facility_dark',sides=8))
    def plate(poly,color,y=-.06,thickness=.025):
        if sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(poly,poly[1:]+poly[:1]))<0:poly=list(reversed(poly))
        n=len(poly);vertices=[[x,yy,z] for yy in (y,y+thickness) for x,z in poly];faces=[list(range(n)),list(reversed(range(n,2*n)))]+[[i,(i+1)%n,(i+1)%n+n,i+n] for i in range(n)];parts.append({'vertices':vertices,'faces':faces,'material':color})
    def inset(poly,factor):
        cx=sum(p[0] for p in poly)/len(poly);cz=sum(p[1] for p in poly)/len(poly);return [[cx+(x-cx)*factor,cz+(z-cz)*factor] for x,z in poly]
    def stroke(a,b,width=.025,color='facility_label',y=-.071):
        dx,dz=b[0]-a[0],b[1]-a[1];n=math.hypot(dx,dz);nx,nz=-dz/n*width/2,dx/n*width/2
        plate([[a[0]+nx,a[1]+nz],[a[0]-nx,a[1]-nz],[b[0]-nx,b[1]-nz],[b[0]+nx,b[1]+nz]],color,y,.0015)
    center=2.97
    if kind=='SIGN_STOP':
        poly=[[-w/2,3.4],[w/2,3.4],[0,2.55]] if value['rule']=='JP' else [[-w/2+.16,2.55],[w/2-.16,2.55],[w/2,2.71],[w/2,3.24],[w/2-.16,3.4],[-w/2+.16,3.4],[-w/2,3.24],[-w/2,2.71]]
        plate(poly,'facility_label');plate(inset(poly,.89),'facility_red',-.064,.002)
        glyphs={
         'S':[[(1,1),(0,1),(0,.5),(1,.5),(1,0),(0,0)]],
         'T':[[(0,1),(1,1)],[(.5,1),(.5,0)]],
         'O':[[(0,0),(0,1),(1,1),(1,0),(0,0)]],
         'P':[[(0,0),(0,1),(1,1),(1,.5),(0,.5)]]}
        base=3.10 if value['rule']=='JP' else 2.88;size=.105
        for i,char in enumerate('STOP'):
            for line in glyphs[char]:
                for a,b in zip(line,line[1:]):stroke([-.24+i*.125+a[0]*size,base+a[1]*.17],[-.24+i*.125+b[0]*size,base+b[1]*.17],.018)
    elif kind=='SIGN_SPEED':
        poly=[[w/2*math.cos(i*math.tau/48),center+w/2*math.sin(i*math.tau/48)] for i in range(48)];plate(poly,'facility_red');plate(inset(poly,.78),'facility_label',-.064,.002)
        lines=[((0,1),(1,1)),((1,1),(1,.5)),((1,.5),(1,0)),((0,0),(1,0)),((0,.5),(0,0)),((0,1),(0,.5)),((0,.5),(1,.5))];digits=['012345','12','01643','01236','1256','05236','054236','012','0123456','012356']
        for i,char in enumerate(str(value['speed'])):
            for key in digits[int(char)]:
                a,b=lines[int(key)];stroke([-.25+i*.28+a[0]*.21,center-.18+a[1]*.36],[-.25+i*.28+b[0]*.21,center-.18+b[1]*.36],.026,'facility_dark')
    else:
        poly=[[-w/2,2.55],[w/2,2.55],[w/2,3.4],[-w/2,3.4]];plate(poly,'facility_label');plate(inset(poly,.91),'facility_blue',-.064,.002)
        if kind=='SIGN_DIRECTION':
            arrow=[[-.055,-.27],[.055,-.27],[.055,.07],[.20,.07],[0,.29],[-.20,.07],[-.055,.07]];angle={'STRAIGHT':0,'LEFT':math.pi/2,'RIGHT':-math.pi/2}[value['arrow']];c,s=math.cos(angle),math.sin(angle);plate([[c*x-s*z,center+s*x+c*z] for x,z in arrow],'facility_label',-.068,.0015)
        else:
            for z in (-.22,-.15,-.08):stroke([-.27,center+z],[.27,center+z],.023)
            head=[[.045*math.cos(i*math.tau/16),center+.24+.045*math.sin(i*math.tau/16)] for i in range(16)];plate(head,'facility_label',-.068,.0015)
            for a,b in [((0,.18),(-.025,.04)),((-.025,.04),(-.17,-.1)),((-.025,.04),(.14,-.1)),((-.01,.14),(-.15,.04)),((-.01,.14),(.15,.08))]:stroke([a[0],center+a[1]],[b[0],center+b[1]],.035)
    return combine(parts)
