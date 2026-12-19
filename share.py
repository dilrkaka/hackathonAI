"""Temporary read-only sharing for a running local SoftSearch instance."""
import re
import subprocess
import threading
import time
from pathlib import Path

import httpx
import uvicorn

from backend.app.public_demo import LOCAL_STORE, app

DATA = Path(__file__).resolve().parent / "data"
LINK = DATA / "public-url.txt"
STOP = DATA / "stop-public"
ADDRESS = re.compile(r"https://[a-zA-Z0-9.-]+\.lhr\.life\b")
SSH = [
    "ssh.exe", "-F", "none", "-T",
    "-o", "BatchMode=yes", "-o", "IdentitiesOnly=yes", "-o", "IdentityFile=none",
    "-o", "IdentityAgent=none", "-o", "StrictHostKeyChecking=accept-new",
    "-o", "UserKnownHostsFile=data/localhost_known_hosts",
    "-o", "ConnectTimeout=15", "-o", "ServerAliveInterval=30",
    "-o", "ExitOnForwardFailure=yes",
    "-R", "80:127.0.0.1:8011", "nokey@localhost.run",
]


def read_addresses(output):
    for line in output:
        match = ADDRESS.search(line)
        if match:
            url = match.group() + "/store/"
            LINK.write_text(url + "\n", encoding="utf-8")
            print(f"\nСсылка для гостей — {url}\nДля отключения запустите stop_share.cmd.", flush=True)


def publish(server, store):
    STOP.unlink(missing_ok=True)
    LINK.unlink(missing_ok=True)
    print("Открываю временный доступ через localhost.run…", flush=True)
    with subprocess.Popen(SSH, cwd=DATA.parent, stdout=subprocess.PIPE,
                          text=True, encoding="utf-8", errors="replace") as tunnel:
        reader = threading.Thread(target=read_addresses, args=(tunnel.stdout,), daemon=True)
        reader.start()
        try:
            while not server.should_exit and not STOP.exists():
                if tunnel.poll() is not None:
                    raise SystemExit("Туннель закрыт. Для новой ссылки запустите share.cmd.")
                time.sleep(1)
                store.get("/health", timeout=4).raise_for_status()
        finally:
            if tunnel.poll() is None:
                tunnel.terminate()
            tunnel.wait()
            reader.join(timeout=3)
            LINK.unlink(missing_ok=True)
            STOP.unlink(missing_ok=True)


def main():
    DATA.mkdir(exist_ok=True)
    with httpx.Client(base_url=LOCAL_STORE, trust_env=False, timeout=30) as store:
        answer = store.post("/api/search/smart", json={"query": "сервер", "log": False})
        if not answer.raise_for_status().json().get("agent", {}).get("active"):
            raise SystemExit("Qwen недоступна. Проверьте запуск start.cmd.")
        server = uvicorn.Server(uvicorn.Config(
            app, host="127.0.0.1", port=8011, proxy_headers=False,
            access_log=False, limit_concurrency=32,
        ))
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        try:
            while thread.is_alive() and not server.started:
                time.sleep(0.1)
            if not server.started:
                raise SystemExit("Порт 8011 занят. Если доступ уже открыт, см. data/public-url.txt.")
            publish(server, store)
        finally:
            server.should_exit = True
            thread.join(timeout=5)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except httpx.HTTPError:
        raise SystemExit("Нет связи с поиском. Запустите start.cmd и дождитесь готовности сайта.")
