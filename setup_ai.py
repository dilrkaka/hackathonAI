"""Download local inference files. Run once with the project venv."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import hashlib
import zipfile
import time

import httpx

DATA = Path(__file__).resolve().parent / "data"
DATA.mkdir(exist_ok=True)
LLAMA = "https://github.com/ggml-org/llama.cpp/releases/download/b13525/llama-b13525-bin-win-vulkan-x64.zip"
QWEN = "https://huggingface.co/Qwen/Qwen3-1.7B-GGUF/resolve/90862c4b9d2787eaed51d12237eafdfe7c5f6077/Qwen3-1.7B-Q8_0.gguf"



def download(url, name, sha):
    path = DATA / name
    part = path.with_suffix(".part")
    if path.exists():
        with path.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() == sha:
                return path
    for attempt in range(3):
        try:
            offset = part.stat().st_size if part.exists() else 0
            headers = {"Range": f"bytes={offset}-"} if offset else {}
            with httpx.stream("GET", url, headers=headers, follow_redirects=True, timeout=35) as r:
                print(name, r.status_code, r.url.host, flush=True)
                if r.status_code == 416 and offset:
                    part.unlink()
                r.raise_for_status()
                with part.open("ab" if r.status_code == 206 else "wb") as out:
                    for chunk in r.iter_bytes(1024 * 512):
                        out.write(chunk)
                        if out.tell() % (100 * 1024 * 1024) == 0:
                            print(name, out.tell() // (1024 * 1024), "MiB", flush=True)
            with part.open("rb") as f:
                if hashlib.file_digest(f, "sha256").hexdigest() != sha:
                    part.unlink()
                    raise ValueError("Invalid checksum")
            part.replace(path)
            print(name, "ready", flush=True)
            return path
        except (httpx.HTTPError, ValueError) as e:
            print(name, type(e).__name__, str(e)[:90], flush=True)
            time.sleep(2)
    raise RuntimeError(name)


def runtime():
    archive = download(LLAMA, "llama.zip", "9329b384c20ee3f1ca38d7e7fef63ea0da37105cc6bbf2539d62e9001e9b4750")
    with zipfile.ZipFile(archive) as z:
        z.extractall(DATA / "llama")


def model():
    download(QWEN, "qwen.gguf", "061b54daade076b5d3362dac252678d17da8c68f07560be70818cace6590cb1a")


if __name__ == "__main__":
    with ThreadPoolExecutor(2) as pool:
        tasks = [pool.submit(f) for f in (runtime, model)]
        for task in tasks:
            task.result()
