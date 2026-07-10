"""
MongoDB Connection Manager
Provides a simple interface to connect to MongoDB collections.
Falls back to a mock in-memory store if MongoDB is not available.
"""
import logging
from datetime import datetime

logger = logging.getLogger(__name__)

_client = None
_db = None
_use_mock = False
_mock_store = {}

def get_db():
    """Returns the MongoDB database instance (or mock if Mongo is unavailable)."""
    global _client, _db, _use_mock
    if _db is not None:
        return _db
    try:
        from pymongo import MongoClient
        from django.conf import settings
        _client = MongoClient(settings.MONGODB_URI, serverSelectionTimeoutMS=2000)
        _client.server_info()  # triggers connection
        _db = _client[settings.MONGODB_DB_NAME]
        logger.info("Connected to MongoDB successfully.")
        return _db
    except Exception as e:
        logger.warning(f"MongoDB unavailable ({e}). Using in-memory mock store.")
        _use_mock = True
        return MockDB()


class MockCollection:
    """Mimics a pymongo Collection for demo purposes."""
    def __init__(self, name):
        self.name = name
        if name not in _mock_store:
            _mock_store[name] = []

    def find(self, query=None, projection=None):
        data = _mock_store.get(self.name, [])
        if not query:
            return list(data)
        result = []
        for doc in data:
            match = all(doc.get(k) == v for k, v in query.items() if not isinstance(v, dict))
            if match:
                result.append(doc)
        return result

    def find_one(self, query=None):
        results = self.find(query)
        return results[0] if results else None

    def insert_one(self, doc):
        from bson import ObjectId
        doc['_id'] = str(ObjectId())
        doc['created_at'] = datetime.now()
        _mock_store.setdefault(self.name, []).append(doc)
        class R:
            inserted_id = doc['_id']
        return R()

    def insert_many(self, docs):
        for doc in docs:
            self.insert_one(doc)

    def update_one(self, query, update, upsert=False):
        data = _mock_store.get(self.name, [])
        for doc in data:
            if all(doc.get(k) == v for k, v in query.items()):
                if '$set' in update:
                    doc.update(update['$set'])
                return
        if upsert:
            new_doc = {**query}
            if '$set' in update:
                new_doc.update(update['$set'])
            self.insert_one(new_doc)

    def delete_one(self, query):
        data = _mock_store.get(self.name, [])
        for i, doc in enumerate(data):
            if all(doc.get(k) == v for k, v in query.items()):
                data.pop(i)
                return

    def count_documents(self, query=None):
        return len(self.find(query or {}))

    def aggregate(self, pipeline):
        # Basic aggregation support
        return self.find()

    def distinct(self, field, query=None):
        data = self.find(query)
        return list(set(doc.get(field) for doc in data if field in doc))


class MockDB:
    def __getitem__(self, name):
        return MockCollection(name)
    def __getattr__(self, name):
        return MockCollection(name)


def get_collection(name):
    """Returns a named MongoDB collection."""
    db = get_db()
    return db[name]
