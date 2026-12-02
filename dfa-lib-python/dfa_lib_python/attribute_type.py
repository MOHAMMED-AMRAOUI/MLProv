from enum import Enum


class AttributeType(Enum):
    """ This class is a enum with all the possibles attribute types.
    """
    TEXT = 'TEXT'
    LONG_TEXT = 'LONG_TEXT'
    NUMERIC = 'NUMERIC'
    FILE = 'FILE'
    RDFILE = 'RDFILE'
