"""Read a target slot's dimensions; never fit/scale a replacement asset.

Keep the established declared-dimension contract. Existing implicit-envelope
architectural modules use their own pure geometry builder, not a second shape
or a guessed default height. Unknown slots remain unspecified and the existing
resolver rejects bounded assets with dimensions_required.
"""


def slot_dimensions(component,document):
    parameters=component['parameters']
    dimensions=parameters.get('dimensions')
    if dimensions is not None:return list(dimensions)
    if 'width_m' in parameters and 'height_m' in parameters:
        return [parameters['width_m'],parameters.get('depth_m',.24),parameters['height_m']]
    if parameters.get('kit_kind') in ('BALCONY','AWNING','SLAB','PARAPET'):
        from building_creator.generators.facade.kit_modules import geometry
        vertices=geometry(component,document).get('vertices',[])
        if vertices:return [max(v[i] for v in vertices)-min(v[i] for v in vertices) for i in range(3)]
    return None
