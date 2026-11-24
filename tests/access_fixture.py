"""Logical occupied entry fixture; preparation is not native UI evidence."""
from parcel_movement_fixture import fixture as base
from building_creator.core.city import footprint
from building_creator.core.parcel_layout import envelope
from building_creator.generators.building import BuildingGenerator
from building_creator.core.contracts.generation import GenerationContext
from building_creator.application.commands.access import propose

def fixture(fence=True):
    e,c,p,s,k,b=base(fence);shape=footprint(b.parameters);shape['body']=envelope(BuildingGenerator().generate(GenerationContext(b)))
    return e,c,p,s,k,b,{b.building_id:shape}

def controls(e,c,p,s,shapes):
    for index,y in [(1,8.5),(2,9.25),(3,10.)]:
        q=propose(e,c,p,s,'ADD',index,[-9,y,0],shapes)
        if q['blocked']:raise AssertionError(q['report']['reasons'])
        e=q['environment']
    return e
