"""Install and run the pinned quantized MiniLM sentence transformer on CPU."""

import hashlib
from pathlib import Path
from tempfile import NamedTemporaryFile

import httpx
import numpy as np

from backend.config import MODEL_DIR

REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
BASE = (
    f"https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/resolve/{REVISION}"
)
FILES = {
    "tokenizer.json": "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037",
    "onnx/model_quint8_avx2.onnx": "b941bf19f1f1283680f449fa6a7336bb5600bdcd5f84d10ddc5cd72218a0fd21",
}

RERANK_DIR = MODEL_DIR.parent / "reranker"
RERANK_BASE = "https://huggingface.co/cross-encoder/ms-marco-MiniLM-L6-v2/resolve/233902d25c440f23af6f7d6e94d2946bac0bee0a"
RERANK_FILES = {
    "tokenizer.json": "d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66",
    "onnx/model_quint8_avx2.onnx": "c80a8b34256ea453093d612e3ac48d3d965a0c0a48c7906709af8b8e28461bf9",
}

VOCAB_DIR = MODEL_DIR.parent / "e5"
VOCAB_BASE = "https://huggingface.co/Xenova/multilingual-e5-small/resolve/761b726dd34fb83930e26aab4e9ac3899aa1fa78"
VOCAB_FILES = {
    "tokenizer.json": "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39",
    "onnx/model_quantized.onnx": "f80102d3f2a1229f387d3c81909990d8945513e347b0eab049f7de3c6f98c193",
}


def verified(path: Path, digest: str) -> bool:
    if not path.is_file():
        return False
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() == digest


def install(directory=MODEL_DIR, base=BASE, files=FILES):
    directory.mkdir(exist_ok=True, parents=True)
    for name, digest in files.items():
        target = directory / Path(name).name
        if verified(target, digest):
            continue
        print(f"Downloading {name}...")
        with NamedTemporaryFile(dir=directory, delete=False) as tmp:
            temp = Path(tmp.name)
        try:
            with httpx.stream(
                "GET", f"{base}/{name}", follow_redirects=True, timeout=60
            ) as response:
                response.raise_for_status()
                with temp.open("wb") as output:
                    for chunk in response.iter_bytes():
                        output.write(chunk)
            if not verified(temp, digest):
                raise ValueError(f"Checksum mismatch for {name}")
            temp.replace(target)
        finally:
            temp.unlink(missing_ok=True)
    print(f"Verified {directory.name}.")


class Transformer:
    def __init__(self, directory, files, *, pad_token="[PAD]"):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        for name, digest in files.items():
            if not verified(directory / Path(name).name, digest):
                raise FileNotFoundError(
                    "Run python -m backend.recommendation.embeddings"
                )
        self.tokenizer = Tokenizer.from_file(str(directory / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=256)
        self.tokenizer.enable_padding(
            pad_id=self.tokenizer.token_to_id(pad_token), pad_token=pad_token
        )
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        model_name = next(Path(name).name for name in files if name.endswith(".onnx"))
        self.session = ort.InferenceSession(
            str(directory / model_name), options, providers=["CPUExecutionProvider"]
        )

    def infer(self, texts):
        tokens = self.tokenizer.encode_batch(texts)
        inputs = {
            name: np.array([getattr(t, attr) for t in tokens], dtype=np.int64)
            for name, attr in (
                ("input_ids", "ids"),
                ("attention_mask", "attention_mask"),
                ("token_type_ids", "type_ids"),
            )
        }
        feed = {item.name: inputs[item.name] for item in self.session.get_inputs()}
        return self.session.run(None, feed)[0], inputs["attention_mask"]


class Encoder(Transformer):
    def __init__(self, directory=MODEL_DIR, files=FILES, **options):
        super().__init__(directory, files, **options)

    def encode(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.empty((0, 384), dtype=np.float32)
        batches = []
        for start in range(0, len(texts), 16):
            hidden, mask = self.infer(texts[start : start + 16])
            # Exclude padding from the sentence representation before cosine search.
            weights = mask[..., None].astype(np.float32)
            pooled = (hidden * weights).sum(axis=1) / weights.sum(axis=1).clip(min=1)
            batches.append(
                pooled / np.linalg.norm(pooled, axis=1, keepdims=True).clip(min=1e-9)
            )
        return np.ascontiguousarray(np.vstack(batches), dtype=np.float32)


class Reranker(Transformer):
    """Predict relevance by reading the query and each candidate together."""

    def __init__(self):
        super().__init__(RERANK_DIR, RERANK_FILES)

    def scores(self, query: str, documents: list[str]) -> np.ndarray:
        logits = []
        for start in range(0, len(documents), 12):
            batch = [(query, doc) for doc in documents[start : start + 12]]
            values, _ = self.infer(batch)
            logits.extend(values.ravel())
        return np.asarray(logits)


if __name__ == "__main__":
    install()
    install(RERANK_DIR, RERANK_BASE, RERANK_FILES)
    install(VOCAB_DIR, VOCAB_BASE, VOCAB_FILES)
