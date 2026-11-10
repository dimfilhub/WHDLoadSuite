"""Tools for writing into Amiga hard disk images (.hdf)."""
from .volume import HdfVolume, HdfError, HdfEntry, UnsupportedFileSystem, UnformattedPartition

__all__ = ["HdfVolume", "HdfError", "HdfEntry", "UnsupportedFileSystem", "UnformattedPartition"]
