"""Local sentence encoders. Each batch starts with the query vector."""

from functools import cached_property


class MultilingualE5:
    """Load the optional multilingual model once per encoder instance."""

    MODEL_ID = "intfloat/multilingual-e5-small"
    # Pin the weights and tokenizer to the same revision used in the SQLite key.
    REVISION = "614241f622f53c4eeff9890bdc4f31cfecc418b3"

    @cached_property
    def model(self):
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:
            raise RuntimeError("Install E5 dependencies with .venv/bin/python -m pip install -e '.[semantic]'") from exc
        return SentenceTransformer(self.MODEL_ID, revision=self.REVISION)

    @property
    def cache_key(self) -> str:
        return f"{self.MODEL_ID}@{self.REVISION}:passage-v1"

    def __call__(self, question: str, quotes: list[str]) -> list[list[float]]:
        texts = ["query: " + question, *("passage: " + quote for quote in quotes)]
        return self.model.encode(texts, show_progress_bar=False).tolist()
