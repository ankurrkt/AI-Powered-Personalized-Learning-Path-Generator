"""Refresh the allowlisted public learning sources and their local RAG index."""

from app import create_app
from app.rag.service import sync_sources


if __name__ == "__main__":
    application = create_app()
    with application.app_context():
        for result in sync_sources():
            print(f"{result['status']}: {result['url']}")
