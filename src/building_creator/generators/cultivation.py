"""Parcel-local soil, finite dikes, crop rows and stalks as pure plan geometry."""
import math,random
from building_creator.core.cultivation import record,bounds
from building_creator.core.values import seed_for
from building_creator.generators.geometry import box,combine


def geometry(parcel,expression,*,blockout=False):
    v=record(parcel);x0,y0,x1,y1=bounds(parcel);z=v['level'];w=v['dike_width'];h=v['dike_height']
    parts=[box((x1-x0,y1-y0,.035),((x0+x1)/2,(y0+y1)/2,z+.0175),'farm_soil')]
    # Four inside strips meet without duplicate overlapping corner volumes.
    parts.extend([box((x1-x0,w,h),((x0+x1)/2,y0+w/2,z+h/2),'farm_dike'),box((x1-x0,w,h),((x0+x1)/2,y1-w/2,z+h/2),'farm_dike'),box((w,y1-y0-2*w,h),(x0+w/2,(y0+y1)/2,z+h/2),'farm_dike'),box((w,y1-y0-2*w,h),(x1-w/2,(y0+y1)/2,z+h/2),'farm_dike')])
    row_start=x0+w+.5;rows=max(1,math.floor((x1-w-.5-row_start)/v['row_spacing'])+1);count=0
    if not blockout:
        for i in range(rows):
            x=row_start+i*v['row_spacing'];length=y1-y0-2*w-.6
            parts.append(box((.20,length,.10),(x,(y0+y1)/2,z+.07),'farm_soil'))
            plants=max(1,math.floor(length/v['plant_spacing']))
            for j in range(plants):
                rng=random.Random(seed_for(v['seed'],'cultivation',i,j));y=y0+w+.3+(j+.5)*length/plants;top=v['crop_height']*(.9+rng.random()*.2);count+=1
                # Anime broad fans and realistic slender multi-blade clumps
                # differ in geometry even with all compositing disabled.
                blades=3 if expression=='ANIME' else 5;radius=.16 if expression=='ANIME' else .11
                verts=[];faces=[]
                for k in range(blades):
                    a=k*2*math.pi/blades+rng.random()*.3;dx,dy=math.cos(a),math.sin(a);index=len(verts)
                    verts.extend([[x,y,z+.07],[x+dx*radius-dy*.035,y+dy*radius+dx*.035,z+top*.6],[x+dx*radius*1.6,y+dy*radius*1.6,z+top],[x+dx*radius+dy*.035,y+dy*radius-dx*.035,z+top*.6]])
                    faces.append([index,index+1,index+2,index+3])
                parts.append({'vertices':verts,'faces':faces,'material':'farm_crop'})
    result=combine(parts);result.update(kind='ENV_MESH',cultivation=True,rows=rows,crop_count=count);return result
