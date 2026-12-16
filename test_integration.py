import shutil
import subprocess
import httpx

DOCKER_CMD = "podman" if shutil.which("podman") else "docker"

def test_replication():
    file_data = b"Test replication data! " * 150

    r1 = httpx.put("http://localhost:8001/files", files={"file": ("test.txt", file_data)})
    assert r1.status_code == 200
    cid = r1.json()["cid"]

    r2 = httpx.get(f"http://localhost:8002/files/{cid}")
    assert r2.status_code == 200
    assert r2.content == file_data

    subprocess.run([DOCKER_CMD, "stop", "node1"], check=True)

    try:
        r3 = httpx.get(f"http://localhost:8002/files/{cid}")
        assert r3.status_code == 200
        assert r3.content == file_data
    finally:
        subprocess.run([DOCKER_CMD, "start", "node1"], check=True)
