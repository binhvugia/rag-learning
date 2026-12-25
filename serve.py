"""Start the API and the chat page together:  python serve.py   (Ctrl+C stops both)

Same as running `python api.py` and `streamlit run app.py` in two windows. Ports: API_PORT and UI_PORT (.env.example)."""
import os
import subprocess
import sys
import time
import urllib.request

import envfile

envfile.load()
API_PORT, UI_PORT = os.environ.get("API_PORT", "8001"), os.environ.get("UI_PORT", "8502")


def wait_for_api(process, url):
    """Loading the index takes a few seconds. Returns False if the API stopped instead."""
    while process.poll() is None:
        try:
            with urllib.request.urlopen(url, timeout=5):
                return True
        except OSError:  # not listening yet
            time.sleep(0.5)
    return False


def main():
    env = {**os.environ, "API_PORT": API_PORT}
    env.setdefault("API_URL", f"http://localhost:{API_PORT}")
    processes = [subprocess.Popen([sys.executable, "api.py"], env=env)]
    try:
        if not wait_for_api(processes[0], f"http://127.0.0.1:{API_PORT}/health"):
            sys.exit("The API did not start: see the message above.")
        processes.append(subprocess.Popen([sys.executable, "-m", "streamlit", "run", "app.py", "--server.port", UI_PORT], env=env))
        print(f"\nChat: http://localhost:{UI_PORT}    API: http://localhost:{API_PORT}/docs    (Ctrl+C to stop)\n", flush=True)
        while all(p.poll() is None for p in processes):
            time.sleep(1)
        print("One of the two programs stopped, stopping the other.")
    except KeyboardInterrupt:
        pass
    finally:
        for p in processes:
            p.terminate()


if __name__ == "__main__":
    main()
