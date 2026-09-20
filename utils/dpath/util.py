import warnings

from . import (
    _DEFAULT_SENTINEL,
)
from . import (
    delete as ddelete,
)
from . import (
    get as dget,
)
from . import (
    merge as dmerge,
)
from . import (
    new as dnew,
)
from . import (
    search as dsearch,
)
from . import (
    set as dset,
)
from . import (
    values as dvalues,
)
from .types import MergeType


def deprecated(func):
    message = "The dpath.util package is being deprecated. All util functions have been moved to dpath package top level."

    def wrapper(*args, **kwargs):
        warnings.warn(message, DeprecationWarning, stacklevel=2)
        return func(*args, **kwargs)

    return wrapper


@deprecated
def new(obj, path, value, separator="/", creator=None):
    return dnew(obj, path, value, separator, creator)


@deprecated
def delete(obj, glob, separator="/", afilter=None):
    return ddelete(obj, glob, separator, afilter)


@deprecated
def set(obj, glob, value, separator="/", afilter=None):
    return dset(obj, glob, value, separator, afilter)


@deprecated
def get(obj, glob, separator="/", default=_DEFAULT_SENTINEL):
    return dget(obj, glob, separator, default)


@deprecated
def values(obj, glob, separator="/", afilter=None, dirs=True):
    return dvalues(obj, glob, separator, afilter, dirs)


@deprecated
def search(obj, glob, yielded=False, separator="/", afilter=None, dirs=True):
    return dsearch(obj, glob, yielded, separator, afilter, dirs)


@deprecated
def merge(dst, src, separator="/", afilter=None, flags=MergeType.ADDITIVE):
    return dmerge(dst, src, separator, afilter, flags)
