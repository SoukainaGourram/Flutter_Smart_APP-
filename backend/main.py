"""
EMSI ChatBot — Backend FastAPI + Multimodal RAG + Ollama
=========================================================
Architecture :
  Flutter App → POST /chat {message, image_base64?}
                     ↓
            Embedding requête (BGE-M3 + CLIP)
                     ↓
            Recherche Qdrant (texte + images)
                     ↓
            Fusion RRF (Reciprocal Rank Fusion)
                     ↓
            Prompt → Ollama (llava / llama3.2)
                     ↓
              Réponse JSON → Flutter

Démarrage :
    python main.py
"""

from __future__ import annotations

import base64
import io
import os
from contextlib import asynccontextmanager
from typing import Optional

import numpy as np
import torch
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from PIL import Image
from pydantic import BaseModel
from qdrant_client import QdrantClient
from sentence_transformers import SentenceTransformer
from transformers import CLIPModel, CLIPProcessor
import ollama

# ── Configuration ──────────────────────────────────────────────────────
QDRANT_PATH      = "./qdrant_storage"
TEXT_COLLECTION  = "emsi_text"
IMAGE_COLLECTION = "emsi_images"
TOP_K            = 8   # Plus de contexte = meilleures réponses
LLM_MODEL        = "llama3.2"
VLM_MODEL        = "llava"

# ── Variables globales (initialisées dans le lifespan) ─────────────────
text_model   = None
clip_model   = None
clip_processor = None
qdrant       = None

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Charge les modèles UNE SEULE FOIS au démarrage du worker."""
    global text_model, clip_model, clip_processor, qdrant
    print("⏳ Chargement BGE-M3...")
    text_model = SentenceTransformer("BAAI/bge-m3")
    print("⏳ Chargement CLIP...")
    clip_model = CLIPModel.from_pretrained("openai/clip-vit-base-patch32")
    clip_processor = CLIPProcessor.from_pretrained("openai/clip-vit-base-patch32")
    clip_model.eval()
    print("⏳ Connexion Qdrant...")
    qdrant = QdrantClient(path=QDRANT_PATH)
    print("✅ Backend prêt !")
    yield
    # Nettoyage à l'arrêt
    if qdrant:
        qdrant.close()

# ── FastAPI ───────────────────────────────────────────────────────────
app = FastAPI(title="EMSI ChatBot RAG API", version="2.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Schémas ───────────────────────────────────────────────────────────
class ChatRequest(BaseModel):
    message: str = ""
    image_base64: Optional[str] = None

class ChatResponse(BaseModel):
    response: str
    sources: list[dict] = []


# ── Fonctions d'embedding ─────────────────────────────────────────────
def embed_text_query(text: str) -> list[float]:
    vec = text_model.encode([text], normalize_embeddings=True)
    return vec[0].tolist()


def embed_image_query(b64: str) -> list[float]:
    img = Image.open(io.BytesIO(base64.b64decode(b64))).convert("RGB")
    inputs = clip_processor(images=img, return_tensors="pt")
    with torch.no_grad():
        out = clip_model.get_image_features(**inputs)
        feats = out.pooler_output if hasattr(out, 'pooler_output') else out
        feats = feats / feats.norm(dim=-1, keepdim=True)
    return feats[0].tolist()


def embed_text_for_image(text: str) -> list[float]:
    """Encode du texte dans l'espace CLIP pour chercher des images similaires."""
    inputs = clip_processor(text=[text], return_tensors="pt", padding=True)
    with torch.no_grad():
        out = clip_model.get_text_features(**inputs)
        feats = out.pooler_output if hasattr(out, 'pooler_output') else out
        feats = feats / feats.norm(dim=-1, keepdim=True)
    return feats[0].tolist()


# ── Retrieval + RRF ───────────────────────────────────────────────────
def rrf_fusion(rank_lists: list[list[str]], k: int = 60) -> list[str]:
    """Reciprocal Rank Fusion : fusionne plusieurs listes de résultats."""
    scores: dict[str, float] = {}
    for ranks in rank_lists:
        for rank, doc_id in enumerate(ranks):
            scores[doc_id] = scores.get(doc_id, 0) + 1 / (k + rank + 1)
    return sorted(scores, key=scores.get, reverse=True)


def retrieve(message: str, image_b64: Optional[str], top_k: int = TOP_K):
    """Recherche multimodale dans Qdrant + fusion RRF.
    Retourne (results, priority_image_id) où priority_image_id est l'image
    à montrer en priorité (cross-modal page-match ou image visuelle directe).
    """
    text_ids, image_ids = [], []
    text_results, image_results = [], []
    priority_image_id = None  # Image à forcer dans la réponse

    # ── Recherche texte (BGE-M3) ──────────────────────────────────
    if message.strip():
        text_vec = embed_text_query(message)
        try:
            res = qdrant.query_points(collection_name=TEXT_COLLECTION, query=text_vec, limit=top_k)
            for h in res.points:
                text_ids.append(h.id)
                text_results.append({
                    "id": h.id,
                    "type": "text",
                    "text": h.payload.get("text", ""),
                    "page": h.payload.get("page"),
                    "score": h.score,
                })
            print(f"✅ Texte retrieval: {len(text_results)} résultats, top page: {text_results[0]['page'] if text_results else None}")
        except Exception as e:
            print(f"⚠️ Erreur recherche texte: {e}")

    # ── Images des mêmes pages que les résultats texte (page-level cross-modal) ──
    # C'est le meilleur moyen de trouver la photo du directeur page 5
    if text_results:
        from qdrant_client.models import Filter, FieldCondition, MatchAny
        best_page = text_results[0]["page"]
        try:
            page_filter = Filter(must=[FieldCondition(key="page", match=MatchAny(any=[best_page]))])
            res = qdrant.scroll(collection_name=IMAGE_COLLECTION, scroll_filter=page_filter,
                                limit=1, with_payload=True)
            for h in res[0]:
                if h.id in image_ids:
                    image_ids.remove(h.id)
                image_ids.insert(0, h.id)
                image_results = [r for r in image_results if r["id"] != h.id]
                cross_img = {
                    "id": h.id,
                    "type": "image",
                    "image_base64": h.payload.get("image_base64", ""),
                    "page": h.payload.get("page"),
                    "score": 0.99,
                }
                image_results.insert(0, cross_img)
                priority_image_id = h.id  # ← Image prioritaire = cross-modal de la meilleure page texte
            print(f"✅ Cross-modal Text→Image (page {best_page}): image trouvée id={priority_image_id}")
        except Exception as e:
            print(f"⚠️ Erreur page-match images: {e}")

    # ── Recherche image par texte (CLIP text→image) ───────────────
    if message.strip():
        clip_text_vec = embed_text_for_image(message)
        try:
            res = qdrant.query_points(collection_name=IMAGE_COLLECTION, query=clip_text_vec, limit=top_k)
            for h in res.points:
                if h.id not in image_ids:  # Ne pas écraser le cross-modal prioritaire
                    image_ids.append(h.id)
                    image_results.append({
                        "id": h.id,
                        "type": "image",
                        "image_base64": h.payload.get("image_base64", ""),
                        "page": h.payload.get("page"),
                        "score": h.score,
                    })
            print(f"✅ CLIP Text→Image: {len(res.points)} résultats")
        except Exception as e:
            print(f"⚠️ Erreur recherche image/texte: {e}")

    # ── Recherche image par image (CLIP image→image) ──────────────
    if image_b64:
        img_vec = embed_image_query(image_b64)
        try:
            res = qdrant.query_points(collection_name=IMAGE_COLLECTION, query=img_vec, limit=top_k)
            # L'image visuelle directe prend la priorité absolue
            if res.points:
                top_hit = res.points[0]
                if top_hit.id in image_ids:
                    image_ids.remove(top_hit.id)
                image_ids.insert(0, top_hit.id)
                image_results = [r for r in image_results if r["id"] != top_hit.id]
                image_results.insert(0, {
                    "id": top_hit.id,
                    "type": "image",
                    "image_base64": top_hit.payload.get("image_base64", ""),
                    "page": top_hit.payload.get("page"),
                    "score": top_hit.score,
                })
                priority_image_id = top_hit.id  # ← Image visuelle directe prend la priorité
                print(f"✅ CLIP Image→Image: top score={top_hit.score:.3f} page={top_hit.payload.get('page')}")
            for h in res.points[1:]:
                if h.id not in image_ids:
                    image_ids.append(h.id)
                    image_results.append({
                        "id": h.id,
                        "type": "image",
                        "image_base64": h.payload.get("image_base64", ""),
                        "page": h.payload.get("page"),
                        "score": h.score,
                    })
        except Exception as e:
            print(f"⚠️ Erreur recherche image/image: {e}")

        # ── Cross-modal Image -> Texte (récupérer le texte de la page de l'image) ──
        if image_results:
            top_img_page = image_results[0].get("page")
            if top_img_page:
                from qdrant_client.models import Filter, FieldCondition, MatchAny
                try:
                    p_filter = Filter(must=[FieldCondition(key="page", match=MatchAny(any=[top_img_page]))])
                    t_res = qdrant.scroll(collection_name=TEXT_COLLECTION, scroll_filter=p_filter, limit=3, with_payload=True)
                    for pt in t_res[0]:
                        if pt.id in text_ids:
                            text_ids.remove(pt.id)
                        text_ids.insert(0, pt.id)
                        text_results = [r for r in text_results if r["id"] != pt.id]
                        text_results.insert(0, {
                            "id": pt.id,
                            "type": "text",
                            "text": pt.payload.get("text", ""),
                            "page": pt.payload.get("page"),
                            "score": 0.99,
                        })
                    print(f"✅ Image→Text cross-modal (page {top_img_page}): {len(t_res[0])} chunks ajoutés")
                except Exception as e:
                    print(f"⚠️ Erreur Image→Text: {e}")

    # ── Fusion RRF ────────────────────────────────────────────────
    all_results = {r["id"]: r for r in text_results + image_results}
    fused_ids = rrf_fusion([text_ids, image_ids])[:top_k]
    # S'assurer que les éléments prioritaires sont dans les résultats
    priority_ids = []
    if text_ids: priority_ids.append(text_ids[0])
    if priority_image_id: priority_ids.append(priority_image_id)
    for pid in priority_ids:
        if pid in all_results and pid not in fused_ids:
            fused_ids.insert(0, pid)
    fused_ids = fused_ids[:top_k]
    results = [all_results[i] for i in fused_ids if i in all_results]
    return results, priority_image_id


def build_prompt(message: str, context_chunks: list[dict], has_user_image: bool = False) -> str:
    """Construit le prompt RAG avec le contexte récupéré."""
    system = (
        "Tu es l'assistant officiel de l'EMSI (École Marocaine des Sciences de l'Ingénieur). "
        "Réponds UNIQUEMENT en français, de façon concise et directe (2-3 phrases max). "
        "RÈGLE ABSOLUE : utilise UNIQUEMENT les informations du CONTEXTE BROCHURE ci-dessous. "
    )
    if has_user_image:
        system += (
            "L'utilisateur a envoyé une photo. "
            "Identifie IMMÉDIATEMENT et DIRECTEMENT la personne selon le contexte : "
            "son nom complet et sa fonction à l'EMSI. "
            "Commence ta réponse par 'Il s'agit de...' ou 'C'est ...' suivi du nom et de la fonction. "
        )
    system += (
        "Si l'information n'est pas dans le contexte, dis : "
        "'Cette information ne figure pas dans la brochure EMSI fournie.' "
        "Ne propose JAMAIS de sites web.\n\n"
    )
    text_chunks = [c for c in context_chunks if c["type"] == "text"]
    image_chunks = [c for c in context_chunks if c["type"] == "image"]

    context_parts = []
    for i, chunk in enumerate(text_chunks, 1):
        context_parts.append(f"[Extrait {i} — Page {chunk['page']}]\n{chunk['text']}")

    for i, chunk in enumerate(image_chunks, 1):
        context_parts.append(f"[Image {i} — Page {chunk['page']}] (visuel extrait de la brochure EMSI)")

    context_str = "\n\n---\n\n".join(context_parts) if context_parts else "Aucun contexte trouvé dans la brochure."
    user_q = message.strip() if message.strip() else ("Qui est cette personne ?" if has_user_image else "Décris cette image.")
    return (
        f"{system}"
        f"=== CONTEXTE BROCHURE EMSI ===\n{context_str}\n\n"
        f"=== QUESTION DE L'UTILISATEUR ===\n{user_q}\n\n"
        f"=== TA RÉPONSE (en français, basée uniquement sur le contexte) ==="
    )


# ── Endpoint principal /chat ───────────────────────────────────────────
@app.post("/chat", response_model=ChatResponse)
async def chat(req: ChatRequest) -> ChatResponse:
    # 1. Retrieval multimodal
    results, priority_image_id = retrieve(req.message, req.image_base64)

    # 2. Construction du prompt
    prompt = build_prompt(req.message, results, has_user_image=(req.image_base64 is not None))

    # Inclure les images seulement si l'utilisateur les demande explicitement
    image_keywords = ["image", "photo", "picture", "montre", "affiche", "voir", "visuel", "illustration", "qui", "directeur", "personne"]
    wants_image = any(kw in (req.message or "").lower() for kw in image_keywords) or req.image_base64 is not None

    # Sélectionner l'image prioritaire (cross-modal de la bonne page)
    target_img_id = None
    if wants_image:
        # 1. L'image identifiée comme prioritaire par retrieve() (cross-modal ou visuelle)
        if priority_image_id:
            # Vérifier qu'elle est bien dans les résultats avec une image_base64
            for r in results:
                if r["id"] == priority_image_id and r.get("image_base64"):
                    target_img_id = priority_image_id
                    break
        # 2. Sinon première image valide dans les résultats
        if not target_img_id:
            for r in results:
                if r["type"] == "image" and r.get("image_base64"):
                    target_img_id = r["id"]
                    break
    print(f"🎯 target_img_id={target_img_id}, priority_image_id={priority_image_id}, wants_image={wants_image}")

    sources = []
    for r in results:
        s = {
            "type": r["type"],
            "page": r.get("page"),
            "score": round(r.get("score", 0), 3),
        }
        if wants_image and r.get("id") == target_img_id:
            s["image_base64"] = r["image_base64"]  # 1 seule image (exacte)
        sources.append(s)

    # 3. Appel Ollama
    try:
        # Stratégie rapide : si l'utilisateur envoie une image ET que CLIP a trouvé
        # une correspondance avec score élevé dans Qdrant, on utilise llama3.2 (texte)
        # avec le contexte cross-modal → 5-10x plus rapide que llava
        use_fast_path = False
        if req.image_base64 and priority_image_id:
            # Chercher le score CLIP de l'image trouvée
            for r in results:
                if r["id"] == priority_image_id and r.get("score", 0) >= 0.80:
                    use_fast_path = True
                    print(f"⚡ Fast path activé (CLIP score={r['score']:.3f} ≥ 0.80) → llama3.2")
                    break

        if use_fast_path or not req.image_base64:
            # Mode texte seul : llama3.2 (rapide, précis sur le texte)
            response = ollama.chat(
                model=LLM_MODEL,
                messages=[{"role": "user", "content": prompt}],
            )
        else:
            # Mode multimodal : llava — seulement si CLIP n'a pas trouvé de match
            user_img_bytes = base64.b64decode(req.image_base64)
            print("🐢 Fallback llava (pas de match CLIP suffisant)")
            response = ollama.chat(
                model=VLM_MODEL,
                messages=[{
                    "role": "user",
                    "content": prompt,
                    "images": [user_img_bytes],
                }],
            )

        answer = response["message"]["content"]

    except Exception as e:
        answer = (
            f"⚠️ Ollama inaccessible : {e}\n\n"
            f"Vérifiez qu'Ollama est lancé (`ollama serve`) et que les modèles sont installés :\n"
            f"  ollama pull llama3.2\n"
            f"  ollama pull llava"
        )

    return ChatResponse(response=answer, sources=sources)


# ── Endpoint santé ─────────────────────────────────────────────────────
@app.get("/health")
async def health():
    collections = []
    try:
        collections = [c.name for c in qdrant.get_collections().collections]
    except Exception:
        pass
    return {
        "status": "ok",
        "qdrant_collections": collections,
        "models": {"text": "BAAI/bge-m3", "image": "CLIP-ViT-B/32", "llm": LLM_MODEL, "vlm": VLM_MODEL},
    }


# ── Endpoint ingestion à la volée (optionnel) ─────────────────────────
@app.post("/ingest")
async def ingest_endpoint(pdf_path: str):
    """Lance l'ingestion d'un PDF directement via l'API."""
    import subprocess, sys
    result = subprocess.run(
        [sys.executable, "ingest.py", "--pdf", pdf_path],
        capture_output=True, text=True
    )
    return {"stdout": result.stdout, "stderr": result.stderr, "returncode": result.returncode}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=False, workers=1)
