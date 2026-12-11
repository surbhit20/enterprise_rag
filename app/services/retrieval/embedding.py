import vertexai
from vertexai.language_models import TextEmbeddingInput, TextEmbeddingModel
from app.config import settings

model = None
BATCH_SIZE = 50

def get_embedding_model():
    global model
    if model is None:
        # Initialize Vertex AI before loading the model
        vertexai.init(project=settings.PROJECT_ID, location=settings.LOCATION)
        # Reverting to TextEmbeddingModel for stability
        model = TextEmbeddingModel.from_pretrained("text-embedding-004")
    return model

def embed_query(query: str):
    """Embeds a single search query (task_type=RETRIEVAL_QUERY)."""
    model = get_embedding_model()
    inputs = [TextEmbeddingInput(query, task_type="RETRIEVAL_QUERY")]
    embeddings = model.get_embeddings(inputs)
    return embeddings[0].values

def embed_texts(texts: list[str]):
    """Embeds document chunks in batches (task_type=RETRIEVAL_DOCUMENT)."""
    model = get_embedding_model()
    all_embeddings = []

    for i in range(0, len(texts), BATCH_SIZE):
        batch = [
            TextEmbeddingInput(text, task_type="RETRIEVAL_DOCUMENT")
            for text in texts[i:i+BATCH_SIZE]
        ]
        embeddings = model.get_embeddings(batch)
        all_embeddings.extend([e.values for e in embeddings])

    return all_embeddings
