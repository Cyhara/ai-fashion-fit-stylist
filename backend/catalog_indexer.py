import json
import os
import chromadb
import open_clip
import torch
from PIL import Image

CATALOG_PATH = "data/catalog.json"
CHROMA_DIR = "data/chroma_db"
COLLECTION_NAME = "fashion_catalog"


class FashionCatalogIndex:
    def __init__(self):
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        self.model, _, self.preprocess = open_clip.create_model_and_transforms(
            "ViT-B-32", pretrained="laion2b_s34b_b79k", device=self.device
        )
        self.tokenizer = open_clip.get_tokenizer("ViT-B-32")
        self.client = chromadb.PersistentClient(path=CHROMA_DIR)
        self.collection = self.client.get_or_create_collection(
            name=COLLECTION_NAME,
            metadata={"hnsw:space": "cosine"},
        )

    def _encode_text(self, text: str) -> list[float]:
        tokens = self.tokenizer([text]).to(self.device)
        with torch.no_grad():
            features = self.model.encode_text(tokens)
            features /= features.norm(dim=-1, keepdim=True)
        return features.squeeze(0).cpu().tolist()

    def _encode_image(self, image_path: str) -> list[float]:
        image = self.preprocess(Image.open(image_path).convert("RGB")).unsqueeze(0).to(self.device)
        with torch.no_grad():
            features = self.model.encode_image(image)
            features /= features.norm(dim=-1, keepdim=True)
        return features.squeeze(0).cpu().tolist()

    def index_catalog(self, catalog_path: str = CATALOG_PATH) -> int:
        with open(catalog_path, "r", encoding="utf-8") as f:
            items = json.load(f)

        ids, embeddings, metadatas, documents = [], [], [], []

        for item in items:
            rich_text = (
                f"{item['name']} ({item['category']}). {item['description']} "
                f"Fabric: {item['fabric']}. Colors: {', '.join(item['color_palette'])}. "
                f"Occasions: {', '.join(item['occasion'])}."
            )

            text_vec = self._encode_text(rich_text)
            if os.path.exists(item["image_path"]):
                img_vec = self._encode_image(item["image_path"])
                # Blend normalized image + text embeddings for multimodal search
                blended = [(0.6 * i + 0.4 * t) for i, t in zip(img_vec, text_vec)]
                norm = sum(x * x for x in blended) ** 0.5
                final_vec = [x / norm for x in blended]
            else:
                final_vec = text_vec

            ids.append(item["id"])
            embeddings.append(final_vec)
            documents.append(rich_text)
            metadatas.append({
                "id": item["id"],
                "name": item["name"],
                "category": item["category"],
                "price": int(item["price"]),
                "in_stock": bool(item["in_stock"]),
                "custom_tailoring": bool(item["custom_tailoring_available"]),
                "raw_json": json.dumps(item),
            })

        self.collection.upsert(
            ids=ids,
            embeddings=embeddings,
            metadatas=metadatas,
            documents=documents,
        )
        return len(ids)

    def search_items(
        self,
        query: str,
        max_price: int | None = None,
        category: str | None = None,
        top_k: int = 5,
    ) -> list[dict]:
        query_vec = self._encode_text(query)

        filters = [{"in_stock": {"$eq": True}}]
        if max_price is not None:
            filters.append({"price": {"$lte": max_price}})
        if category:
            filters.append({"category": {"$eq": category}})

        where_clause = filters[0] if len(filters) == 1 else {"$and": filters}

        results = self.collection.query(
            query_embeddings=[query_vec],
            n_results=top_k,
            where=where_clause,
        )

        matched_items = []
        for meta in results.get("metadatas", [[]])[0]:
            matched_items.append(json.loads(meta["raw_json"]))
        return matched_items


if __name__ == "__main__":
    indexer = FashionCatalogIndex()
    count = indexer.index_catalog()
    print(f"Indexed {count} catalog items into ChromaDB.")
    sample = indexer.search_items("outdoor wedding guest outfit", max_price=30000)
    print("Sample matches:", [item["name"] for item in sample])