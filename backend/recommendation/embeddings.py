"""Install and run the pinned quantized MiniLM sentence transformer on CPU."""

import hashlib
from pathlib import Path
from tempfile import NamedTemporaryFile

import httpx
import numpy as np

from backend.config import MODEL_DIR

REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
BASE = f"https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/resolve/{REVISION}"
FILES = {
    "tokenizer.json": "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037",
    "onnx/model_quint8_avx2.onnx": "b941bf19f1f1283680f449fa6a7336bb5600bdcd5f84d10ddc5cd72218a0fd21",
}


def verified(path: Path, digest: str) -> bool:
    if not path.is_file():
        return False
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() == digest


def install():
    MODEL_DIR.mkdir(exist_ok=True, parents=True)
    for name, digest in FILES.items():
        target = MODEL_DIR / Path(name).name
        if verified(target, digest):
            continue
        print(f"Downloading {name}...")
        with NamedTemporaryFile(dir=MODEL_DIR, delete=False) as tmp:
            temp = Path(tmp.name)
        try:
            with httpx.stream("GET", f"{BASE}/{name}", follow_redirects=True, timeout=60) as response:
                response.raise_for_status()
                with temp.open("wb") as output:
                    for chunk in response.iter_bytes():
                        output.write(chunk)
            if not verified(temp, digest):
                raise ValueError(f"Checksum mismatch for {name}")
            temp.replace(target)
        finally:
            temp.unlink(missing_ok=True)
    print("MiniLM files verified.")


class Encoder:
    def __init__(self):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        for name, digest in FILES.items():
            if not verified(MODEL_DIR / Path(name).name, digest):
                raise FileNotFoundError("Run python -m backend.recommendation.embeddings")
        self.tokenizer = Tokenizer.from_file(str(MODEL_DIR / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=256)
        self.tokenizer.enable_padding()
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        self.session = ort.InferenceSession(
            str(MODEL_DIR / "model_quint8_avx2.onnx"), options, providers=["CPUExecutionProvider"]
        )

    def encode(self, texts: list[str]) -> np.ndarray:
        batches = []
        for start in range(0, len(texts), 16):
            tokens = self.tokenizer.encode_batch(texts[start:start + 16])
            mask = np.array([t.attention_mask for t in tokens], dtype=np.int64)
            inputs = {
                "input_ids": np.array([t.ids for t in tokens], dtype=np.int64),
                "attention_mask": mask,
                "token_type_ids": np.zeros_like(mask),
            }
            hidden = self.session.run(None, inputs)[0]
            # Exclude padding from the sentence representation before cosine search.
            weights = mask[..., None].astype(np.float32)
            pooled = (hidden * weights).sum(axis=1) / weights.sum(axis=1).clip(min=1)
            batches.append(pooled / np.linalg.norm(pooled, axis=1, keepdims=True).clip(min=1e-9))
        return np.ascontiguousarray(np.vstack(batches), dtype=np.float32)


if __name__ == "__main__":
    install()
