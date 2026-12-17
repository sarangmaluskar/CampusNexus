"""MongoDB database layer package for CampusNexus."""

from database.mongo import (
    COLLECTIONS,
    get_client,
    get_collection,
    get_db,
    ping_db,
    serialize_doc,
    serialize_list,
    to_object_id,
)

__all__ = [
    "COLLECTIONS",
    "get_client",
    "get_collection",
    "get_db",
    "ping_db",
    "serialize_doc",
    "serialize_list",
    "to_object_id",
]
