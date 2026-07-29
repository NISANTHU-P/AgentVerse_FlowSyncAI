import chromadb
from chromadb.config import Settings
from core.config import settings

class MemoryStore:
    def __init__(self):
        self.client = chromadb.PersistentClient(
            path=settings.CHROMA_DB_PATH,
            settings=Settings(anonymized_telemetry=False)
        )
        self.collection = self.client.get_or_create_collection(name=settings.CHROMA_COLLECTION_NAME)
        
    def add_documents(self, documents: list[str], metadatas: list[dict], ids: list[str]):
        self.collection.add(
            documents=documents,
            metadatas=metadatas,
            ids=ids
        )
        
    def query_memory(self, user_id: str, query: str) -> list[str]:
        results = self.collection.query(
            query_texts=[query],
            n_results=settings.VECTOR_SEARCH_TOP_K,
            where={"user_id": user_id}
        )
        if results["documents"] and len(results["documents"]) > 0:
            return results["documents"][0]
        return []

memory_store = MemoryStore()
