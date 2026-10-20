"""Procedural wall finishes; these explicitly require baking for engine textures."""
import math


def wall_texture(tree,shader,appearance,color):
    pattern=appearance['material.wall_texture']
    if pattern not in ('PLASTER','BRICK'):
        raise ValueError('Unknown wall surface finish')
    scale=appearance.get('material.texture_scale',6.)
    strength=appearance.get('material.texture_strength',.25)
    if (not isinstance(scale,(int,float)) or not math.isfinite(scale) or not .1<=scale<=100 or
            not isinstance(strength,(int,float)) or not math.isfinite(strength) or not 0<=strength<=1):
        raise ValueError('Invalid wall surface scale or strength')
    coords=tree.nodes.new('ShaderNodeTexCoord')
    texture=tree.nodes.new('ShaderNodeTexBrick' if pattern=='BRICK' else 'ShaderNodeTexNoise')
    texture.label='BC wall finish'
    texture.inputs['Scale'].default_value=scale
    mapping=appearance.get('material.mapping','OBJECT')
    # Generated UVs use metres on each major face, keeping brick courses upright.
    tree.links.new(coords.outputs['UV' if pattern=='BRICK' or mapping=='UV' else
                                 'Generated' if mapping=='GENERATED' else 'Object'],texture.inputs['Vector'])
    if pattern=='BRICK':
        texture.inputs['Color1'].default_value=(.85,.85,.85,1)
        texture.inputs['Color2'].default_value=(1,1,1,1)
        texture.inputs['Mortar'].default_value=(.38,.38,.38,1)
        texture.inputs['Mortar Size'].default_value=.025
    mix=tree.nodes.new('ShaderNodeMixRGB'); mix.blend_type='MULTIPLY'
    mix.inputs[0].default_value=strength
    old=next(iter(shader.inputs['Base Color'].links),None)
    if old:
        tree.links.new(old.from_socket,mix.inputs[1])
    else:
        mix.inputs[1].default_value=color
    tree.links.new(texture.outputs['Color' if pattern=='BRICK' else 'Fac'],mix.inputs[2])
    tree.links.new(mix.outputs[0],shader.inputs['Base Color'])
    bump=tree.nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value=strength
    bump.inputs['Distance'].default_value=.025 if pattern=='BRICK' else .012
    old=next(iter(shader.inputs['Normal'].links),None)
    if old:
        tree.links.new(old.from_socket,bump.inputs['Normal'])
    tree.links.new(texture.outputs['Fac'],bump.inputs['Height'])
    tree.links.new(bump.outputs['Normal'],shader.inputs['Normal'])
