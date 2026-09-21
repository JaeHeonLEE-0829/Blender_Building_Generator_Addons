"""Connect public SDK providers to normal generation without importing plugin internals."""
from building_creator.sdk import runtime_registry, runtime_packs
from building_creator.generators.building import GeneratorRegistry,BuildingGenerator
from building_creator.validation.schema import validate


def generator():
    registry=GeneratorRegistry()
    for name,provider in runtime_registry.implementations('GENERATOR'):
        registry.register(name,provider)
    return BuildingGenerator(registry)


def asset_providers(registry):
    for asset in runtime_packs.assets.all():
        registry.register(asset,owner='data-packs')
    for name,provider in runtime_registry.implementations('ASSET_PROVIDER'):
        for asset in provider.assets():
            registry.register(asset,owner=name)
    return registry


def validate_extensions(blueprint):
    for name,validator in runtime_registry.implementations('VALIDATOR'):
        issues=validator.validate(blueprint)
        if issues:
            raise ValueError('Extension validator '+name+': '+str(issues))


def profile_documents():
    values=list(runtime_packs.documents('profiles'))
    for _,provider in runtime_registry.implementations('PROFILE_PROVIDER'):
        for document in provider.profiles():
            validate(document,'profile'); values.append(document)
    return values


def rule_documents():
    values=list(runtime_packs.documents('rules'))
    for _,provider in runtime_registry.implementations('RULE_PROVIDER'):
        for document in provider.rules():
            validate(document,'rule'); values.append(document)
    return values


def distribution_documents():
    return runtime_packs.documents('distributions')


def localized_document(category, key, language='KO'):
    """Packs use namespaced keys and per-language JSON strings, never executable text."""
    result=None
    for document in runtime_packs.documents(category):
        value=document.get(key)
        if isinstance(value,dict):
            value=value.get(language.lower(),value.get('en'))
        if isinstance(value,str):
            result=value
    return result
