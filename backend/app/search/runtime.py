"""Run a private llama.cpp server tied to the local store process."""
from contextlib import contextmanager
import re
import secrets
import socket
import subprocess
import time

import httpx

from backend.app.search import agent


@contextmanager
def local_model(data):
    binary = next((data / "llama").rglob("llama-server.exe"), None)
    model = data / "qwen.gguf"
    if not binary or not model.is_file():
        print("ИИ не установлен. Для установки запустите setup_ai.py.")
        yield
        return

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    key = secrets.token_hex(24)
    args = [str(binary), "-m", str(model), "--host", "127.0.0.1", "--port", str(port),
            "--api-key", key, "-c", "2048", "-np", "1", "-ngl", "auto", "--no-webui"]
    try:
        devices = subprocess.run([str(binary), "--list-devices"], capture_output=True,
                                 timeout=20, text=True, errors="replace")
        gpu = re.search(r"(Vulkan\d+): NVIDIA", devices.stdout + devices.stderr)
        if gpu:
            args.extend(["--device", gpu.group(1)])
    except (OSError, subprocess.TimeoutExpired) as exc:
        print("Проверка устройства не удалась:", exc)
    with (data / "llama.log").open("w") as log, httpx.Client(
        base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=6,
        headers={"Authorization": f"Bearer {key}"}
    ) as client:
        try:
            proc = subprocess.Popen(args, stdout=log, stderr=log)
        except OSError as exc:
            print("Запуск модели не удался:", exc)
            yield
            return
        try:
            for _ in range(120):
                if proc.poll() is not None:
                    break
                try:
                    if client.get("/health", timeout=1).is_success:
                        # First Vulkan shader compilation may exceed the query timeout.
                        try:
                            client.post("/completion", json={
                                "prompt": "Подготовка к поиску. " * 64, "n_predict": 1,
                                "grammar": "root ::= [AB]"
                            }, timeout=45).raise_for_status()
                        except httpx.HTTPError:
                            break
                        agent.client = client
                        print("Qwen3 1.7B готова", flush=True)
                        break
                except httpx.HTTPError:
                    if proc.poll() is not None:
                        break
                time.sleep(0.5)
            if agent.client is None:
                print("Не удалось запустить ИИ, см. data/llama.log", flush=True)
            yield
        finally:
            agent.client = None
            agent.generate.cache_clear()
            if proc.poll() is None:
                proc.terminate()
            proc.wait()
