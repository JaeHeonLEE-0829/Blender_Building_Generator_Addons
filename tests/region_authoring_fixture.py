"""Prepared existing ground and west region; creation tools author the east."""
from building_creator.generators.environment import hillside
from building_creator.application.commands.village import group_existing
from building_creator.core.city import CityDocument

def fixture():
    e=hillside(size=64,road=False);g=next(iter(e.data['grounds']));r=next(iter(e.data['regions']))
    e=e.edited(lambda d:(d['vegetation'].clear(),d['grounds'][g].update(slope=[0,0],amplitude=0),d['regions'][r].update(bounds=[-32,-32,0,32],name='Existing west')))
    e,c,v=group_existing(e,CityDocument(),'Region authoring test',pivot=[0,0,0])
    return e,c,g,r,v
