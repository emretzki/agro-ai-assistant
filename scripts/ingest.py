import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.chunking import chunk_folder
from app.config import get_settings
from app.llm import build_llm
from app.retriever import build_retriever


def main() -> None:
    parser = argparse.ArgumentParser(description="Dokümanları parçala, embedding üret ve indeksle")
    parser.add_argument("--folder", default="data/docs")
    args = parser.parse_args()

    settings = get_settings()
    llm = build_llm(settings)
    retriever = build_retriever(llm, settings)
    chunks = chunk_folder(Path(args.folder), settings.chunk_size, settings.chunk_overlap)
    count = retriever.index(chunks)
    print(f"{count} parça indekslendi -> {type(retriever).__name__}")


if __name__ == "__main__":
    main()
