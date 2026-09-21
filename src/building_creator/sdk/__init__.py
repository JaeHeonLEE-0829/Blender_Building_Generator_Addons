"""Public v1 extension lifecycle and declarative pack API."""
from .extensions import (DataPack, DataPackRegistry, PluginRegistry, RegistrationContext,
                         compatible, load_data_pack)

SDK_VERSION = '1.0.0'
__all__ = ['SDK_VERSION', 'DataPack', 'DataPackRegistry', 'PluginRegistry',
           'RegistrationContext', 'compatible', 'load_data_pack', 'runtime_registry', 'runtime_packs']
runtime_registry = PluginRegistry(capabilities=('REPETITIVE_FACADE','BALCONY','EXTERNAL_MEP','ROOF_FLAT',
    'ROOF_PITCHED','PORCH','LOADING_DOCK','INDUSTRIAL_MEP'))
runtime_packs = DataPackRegistry()
