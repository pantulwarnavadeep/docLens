"""Token counting with the embedding model's own tokenizer."""

from collections.abc import Callable
from pathlib import Path

from huggingface_hub import hf_hub_download
from tokenizers import Tokenizer

TokenCounter = Callable[[str], int]

BGE_M3 = "BAAI/bge-m3"
BGE_M3_REVISION = "5617a9f61b028005a4858fdac845db406aefb181"


def bge_m3_counter(cache_dir: Path) -> TokenCounter:
    """Downloads the tokenizer, not the model, on first use."""
    path = hf_hub_download(BGE_M3, "tokenizer.json", revision=BGE_M3_REVISION, cache_dir=cache_dir)
    tokenizer = Tokenizer.from_file(path)
    tokenizer.no_truncation()
    return lambda text: len(tokenizer.encode(text, add_special_tokens=False).ids)
