"""Real embeddings from Voyage AI (optional: pip install -e ".[voyage]").

Anthropic doesn't offer an embeddings API and recommends Voyage AI. This
adapter is here so you can compare a learned model with the hashing
embedder on the same eval set (lesson 07). The course never needs it, and
its tests don't run it: they'd need a network and a key (VOYAGE_API_KEY).
"""

import numpy as np

from ragservice.embeddings.base import Kind


class VoyageEmbedder:
    def __init__(self, dim: int = 512, model: str = "voyage-3.5"):
        import voyageai  # imported here so the dependency stays optional

        self.client = voyageai.Client()  # reads VOYAGE_API_KEY
        self.model = model
        self.dim = dim
        self.name = f"{model}-{dim}"

    def embed(self, texts: list[str], kind: Kind = "document") -> np.ndarray:
        result = self.client.embed(texts, model=self.model, input_type=kind, output_dimension=self.dim)
        vectors = np.asarray(result.embeddings, dtype=np.float32)
        norms = np.linalg.norm(vectors, axis=1, keepdims=True)
        return vectors / np.where(norms == 0, 1, norms)
