"""
EMSI ChatBot — Script d'ingestion de la Brochure EMSI
======================================================
Ce script :
  1. Extrait le texte ET les images du PDF via pymupdf
  2. Découpe en chunks (chunking)
  3. Encode le texte avec BGE-M3 (sentence-transformers)
  4. Encode les images avec CLIP (ViT)
  5. Stocke tout dans Qdrant (local, sans Docker)

Exécution (une seule fois) :
    python ingest.py --pdf "C:/Users/hp/Downloads/Brochure-EMSI (1).pdf"
"""

import argparse
import os
import io
import base64
from pathlib import Path

import fitz  # pymupdf
import numpy as np
from PIL import Image
from sentence_transformers import SentenceTransformer
from transformers import CLIPProcessor, CLIPModel
import torch
from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance, VectorParams, PointStruct, PayloadSchemaType
)
import uuid

# ── Configuration ─────────────────────────────────────────────────────
QDRANT_PATH   = "./qdrant_storage"      # stockage local (pas de Docker)
TEXT_COLLECTION  = "emsi_text"
IMAGE_COLLECTION = "emsi_images"
CHUNK_SIZE    = 500                     # caractères par chunk
CHUNK_OVERLAP = 100
TEXT_DIM      = 1024                    # BGE-M3 dimension
IMAGE_DIM     = 512                     # CLIP ViT-B/32 dimension
MIN_IMG_SIZE  = 100                     # ignorer images < 100x100 px

# ── Chargement des modèles ─────────────────────────────────────────────
print("⏳ Chargement de BGE-M3 (texte)...")
text_model = SentenceTransformer("BAAI/bge-m3")

print("⏳ Chargement de CLIP (images)...")
clip_model = CLIPModel.from_pretrained("openai/clip-vit-base-patch32")
clip_processor = CLIPProcessor.from_pretrained("openai/clip-vit-base-patch32")
clip_model.eval()

# ── Qdrant client ──────────────────────────────────────────────────────
client = QdrantClient(path=QDRANT_PATH)


def ensure_collections():
    """Crée les collections Qdrant si elles n'existent pas."""
    existing = [c.name for c in client.get_collections().collections]

    if TEXT_COLLECTION not in existing:
        client.create_collection(
            TEXT_COLLECTION,
            vectors_config=VectorParams(size=TEXT_DIM, distance=Distance.COSINE),
        )
        print(f"✅ Collection '{TEXT_COLLECTION}' créée.")

    if IMAGE_COLLECTION not in existing:
        client.create_collection(
            IMAGE_COLLECTION,
            vectors_config=VectorParams(size=IMAGE_DIM, distance=Distance.COSINE),
        )
        print(f"✅ Collection '{IMAGE_COLLECTION}' créée.")


def chunk_text(text: str, size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP):
    """Découpe le texte en chunks avec chevauchement."""
    chunks = []
    start = 0
    while start < len(text):
        end = start + size
        chunks.append(text[start:end])
        start += size - overlap
    return chunks


def embed_text(texts: list[str]) -> np.ndarray:
    return text_model.encode(texts, normalize_embeddings=True, show_progress_bar=True)


def embed_image(pil_img: Image.Image) -> np.ndarray:
    inputs = clip_processor(images=pil_img, return_tensors="pt")
    with torch.no_grad():
        out = clip_model.get_image_features(**inputs)
        # transformers ≥5.0 returns BaseModelOutputWithPooling — use pooler_output
        feats = out.pooler_output if hasattr(out, 'pooler_output') else out
        feats = feats / feats.norm(dim=-1, keepdim=True)
    return feats[0].numpy()


def image_to_base64(pil_img: Image.Image) -> str:
    buf = io.BytesIO()
    pil_img.save(buf, format="JPEG", quality=70)
    return base64.b64encode(buf.getvalue()).decode()


def ingest_pdf(pdf_path: str):
    path = Path(pdf_path)
    assert path.exists(), f"Fichier introuvable : {pdf_path}"
    print(f"\n📄 Traitement de : {path.name}")

    doc = fitz.open(str(path))
    text_points: list[PointStruct] = []
    image_points: list[PointStruct] = []

    for page_num, page in enumerate(doc, start=1):
        print(f"  📃 Page {page_num}/{len(doc)}")

        # ── 1. Extraction du texte ──────────────────────────────────
        raw_text = page.get_text("text")
        if raw_text.strip():
            chunks = chunk_text(raw_text)
            vectors = embed_text(chunks)
            for i, (chunk, vec) in enumerate(zip(chunks, vectors)):
                text_points.append(PointStruct(
                    id=str(uuid.uuid4()),
                    vector=vec.tolist(),
                    payload={
                        "text": chunk,
                        "page": page_num,
                        "chunk_index": i,
                        "source": path.name,
                    }
                ))

        # ── 2. Extraction des images ────────────────────────────────
        for img_index, img_info in enumerate(page.get_images(full=True)):
            xref = img_info[0]
            base_img = doc.extract_image(xref)
            img_bytes = base_img["image"]

            try:
                pil_img = Image.open(io.BytesIO(img_bytes)).convert("RGB")
                w, h = pil_img.size
                if w < MIN_IMG_SIZE or h < MIN_IMG_SIZE:
                    continue  # ignorer les petites images (logos, bullets…)

                vec = embed_image(pil_img)
                img_b64 = image_to_base64(pil_img)

                image_points.append(PointStruct(
                    id=str(uuid.uuid4()),
                    vector=vec.tolist(),
                    payload={
                        "image_base64": img_b64,
                        "page": page_num,
                        "img_index": img_index,
                        "width": w,
                        "height": h,
                        "source": path.name,
                    }
                ))
            except Exception as e:
                print(f"    ⚠️  Image ignorée (page {page_num}, xref {xref}): {e}")

    doc.close()

    # ── Insertion dans Qdrant ──────────────────────────────────────
    if text_points:
        client.upsert(TEXT_COLLECTION, points=text_points)
        print(f"\n✅ {len(text_points)} chunks texte stockés dans Qdrant.")

    if image_points:
        client.upsert(IMAGE_COLLECTION, points=image_points)
        print(f"✅ {len(image_points)} images stockées dans Qdrant.")

    print("\n🎉 Ingestion terminée ! Lancez maintenant : python main.py")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--pdf", required=True, help="Chemin vers le PDF")
    args = parser.parse_args()

    ensure_collections()
    ingest_pdf(args.pdf)
