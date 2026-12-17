"""Custom Django session backend persisted in MongoDB `sessions` collection."""

from datetime import datetime, timezone
from django.contrib.sessions.backends.base import CreateError, SessionBase
from pymongo.errors import DuplicateKeyError

from database.mongo import get_collection


class SessionStore(SessionBase):
    """PyMongo-backed Django SessionStore using the `sessions` collection."""

    @property
    def _collection(self):
        return get_collection("sessions")

    def _now_utc(self):
        return datetime.now(timezone.utc)

    def load(self):
        doc = self._collection.find_one(
            {
                "session_key": self.session_key,
                "session_data": {"$exists": True},
                "expire_date": {"$gt": self._now_utc()},
            }
        )
        if doc and "session_data" in doc:
            return self.decode(doc["session_data"])
        self._session_key = None
        return {}

    def exists(self, session_key):
        if not session_key:
            return False
        return (
            self._collection.count_documents(
                {
                    "session_key": session_key,
                    "session_data": {"$exists": True},
                },
                limit=1,
            )
            > 0
        )

    def create(self):
        while True:
            self._session_key = self._get_new_session_key()
            try:
                self.save(must_create=True)
            except CreateError:
                continue
            self.modified = True
            return

    def save(self, must_create=False):
        if self.session_key is None:
            return self.create()

        data = self.encode(self._get_session(no_load=must_create))
        expire_date = self.get_expiry_date()
        if expire_date.tzinfo is None:
            expire_date = expire_date.replace(tzinfo=timezone.utc)

        if must_create:
            try:
                self._collection.insert_one(
                    {
                        "session_key": self.session_key,
                        "session_data": data,
                        "expire_date": expire_date,
                        "updated_at": self._now_utc(),
                    }
                )
            except DuplicateKeyError as exc:
                raise CreateError from exc
        else:
            self._collection.update_one(
                {"session_key": self.session_key},
                {
                    "$set": {
                        "session_data": data,
                        "expire_date": expire_date,
                        "updated_at": self._now_utc(),
                    }
                },
                upsert=True,
            )

    def delete(self, session_key=None):
        if session_key is None:
            if self.session_key is None:
                return
            session_key = self.session_key
        self._collection.delete_one({"session_key": session_key})

    @classmethod
    def clear_expired(cls):
        get_collection("sessions").delete_many(
            {"expire_date": {"$lt": datetime.now(timezone.utc)}}
        )
