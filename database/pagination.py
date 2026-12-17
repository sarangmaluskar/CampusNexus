"""Reusable MongoDB pagination helper."""

import math
from database.mongo import serialize_list


def paginate_collection(
    collection,
    query: dict,
    sort: list[tuple[str, int]] | None = None,
    page: int = 1,
    per_page: int = 12,
) -> dict:
    """Query a MongoDB collection with pagination and return serialized items + metadata."""
    page = max(1, int(page or 1))
    per_page = max(1, min(100, int(per_page or 12)))

    total = collection.count_documents(query)
    total_pages = max(1, math.ceil(total / per_page))
    if page > total_pages:
        page = total_pages

    skip = (page - 1) * per_page
    cursor = collection.find(query)
    if sort:
        cursor = cursor.sort(sort)
    docs = list(cursor.skip(skip).limit(per_page))

    return {
        "items": serialize_list(docs),
        "page": page,
        "per_page": per_page,
        "total": total,
        "total_pages": total_pages,
        "has_prev": page > 1,
        "has_next": page < total_pages,
        "prev_page": page - 1 if page > 1 else None,
        "next_page": page + 1 if page < total_pages else None,
    }
