"""Find the KPI definitions that match a question (the retrieval step of RAG).

TF-IDF is used because the glossary is small: it is free, instant and easy to
explain. For hundreds of documents, swap it for embeddings and a vector store.
"""
import json
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

GLOSSARY = json.loads((Path(__file__).parents[1] / "data" / "kpi_glossary.json").read_text())

_texts = [f"{k['name']} {k['meaning']} {k['also_called']}" for k in GLOSSARY]
# Character pieces let "publishing" match "published".
_vectorizer = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)
_matrix = _vectorizer.fit_transform(_texts)


def retrieve(question, k=3):
    scores = cosine_similarity(_vectorizer.transform([question]), _matrix)[0]
    return [GLOSSARY[i] for i in scores.argsort()[::-1][:k] if scores[i] > 0]
