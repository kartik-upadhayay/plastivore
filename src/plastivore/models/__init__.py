"""Model wrappers: device selection, ESM-2, ProteinMPNN.

Nothing in this package reaches the network. Weights are read from local
caches and vendored files, and a missing weight raises `ModelWeightsMissing`
naming the path it expected rather than fetching it.
"""

from plastivore.models.device import DeviceChoice, choose_device, describe_devices

__all__ = ["DeviceChoice", "choose_device", "describe_devices"]
