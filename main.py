import os
import json
import time
import socket
import hashlib
import httpx
import psycopg2
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.responses import Response

app = FastAPI(title="IPFS Node")

CHUNK_SIZE = 1024
DB_URL = os.getenv("DB_URL", "postgresql://postgres:6767@db1:5432/ipfs")
PEER = os.getenv("IPFS_PEER", "")

def get_db():
    return psycopg2.connect(DB_URL)

@app.on_event("startup")
def init_db():
    for _ in range(15):
        try:
            conn = get_db()
            cur = conn.cursor()
            cur.execute("CREATE TABLE IF NOT EXISTS blocks (cid TEXT PRIMARY KEY, data BYTEA);")
            cur.execute("CREATE TABLE IF NOT EXISTS manifests (cid TEXT PRIMARY KEY, info TEXT);")
            conn.commit()
            conn.close()
            return
        except Exception:
            time.sleep(1)

def get_all_peers():
    peers = []
    if PEER:
        peers.append(PEER)
    try:
        ips = socket.gethostbyname_ex("ipfs")[2]
        my_ip = socket.gethostbyname(socket.gethostname())
        for ip in ips:
            if ip != my_ip:
                peers.append(f"http://{ip}:8000")
    except Exception:
        pass
    return list(set(peers))

def get_hash(data: bytes):
    return hashlib.sha256(data).hexdigest()

def cut_file(data: bytes, size: int = CHUNK_SIZE):
    return [data[i : i + size] for i in range(0, len(data), size)]

def make_manifest(filename: str, cids: list):
    info = {"filename": filename, "chunks": cids}
    raw = json.dumps(info).encode("utf-8")
    return get_hash(raw), raw

def join_chunks(chunks: list):
    return b"".join(chunks)

@app.get("/peers")
def show_peers():
    return {"peers": get_all_peers()}

@app.put("/files")
async def upload_file(file: UploadFile = File(...)):
    content = await file.read()
    chunks = cut_file(content)
    cids = []

    conn = get_db()
    cur = conn.cursor()
    for chunk in chunks:
        cid = get_hash(chunk)
        cur.execute("INSERT INTO blocks VALUES (%s, %s) ON CONFLICT DO NOTHING;", (cid, psycopg2.Binary(chunk)))
        cids.append(cid)

    manifest_cid, manifest_raw = make_manifest(file.filename or "file.bin", cids)
    cur.execute("INSERT INTO manifests VALUES (%s, %s) ON CONFLICT DO NOTHING;", (manifest_cid, manifest_raw.decode("utf-8")))
    conn.commit()
    conn.close()

    return {"cid": manifest_cid}

@app.get("/blocks/{cid}")
def get_block(cid: str):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT data FROM blocks WHERE cid = %s;", (cid,))
    row = cur.fetchone()
    conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="Not found")
    return Response(content=bytes(row[0]), media_type="application/octet-stream")

@app.get("/manifests/{cid}")
def get_manifest(cid: str):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT info FROM manifests WHERE cid = %s;", (cid,))
    row = cur.fetchone()
    conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="Not found")
    return json.loads(row[0])

@app.get("/files/{cid}")
async def download_file(cid: str):
    conn = get_db()
    cur = conn.cursor()

    cur.execute("SELECT info FROM manifests WHERE cid = %s;", (cid,))
    row = cur.fetchone()
    manifest = json.loads(row[0]) if row else None

    if not manifest:
        async with httpx.AsyncClient() as client:
            for peer in get_all_peers():
                try:
                    res = await client.get(f"{peer}/manifests/{cid}", timeout=2.0)
                    if res.status_code == 200:
                        manifest = res.json()
                        cur.execute("INSERT INTO manifests VALUES (%s, %s) ON CONFLICT DO NOTHING;", (cid, json.dumps(manifest)))
                        conn.commit()
                        break
                except Exception:
                    continue

    if not manifest:
        conn.close()
        raise HTTPException(status_code=404, detail="Not found")

    chunks = []
    async with httpx.AsyncClient() as client:
        for chunk_cid in manifest["chunks"]:
            cur.execute("SELECT data FROM blocks WHERE cid = %s;", (chunk_cid,))
            b_row = cur.fetchone()
            if b_row:
                chunks.append(bytes(b_row[0]))
                continue

            found = None
            for peer in get_all_peers():
                try:
                    res = await client.get(f"{peer}/blocks/{chunk_cid}", timeout=2.0)
                    if res.status_code == 200:
                        found = res.content
                        cur.execute("INSERT INTO blocks VALUES (%s, %s) ON CONFLICT DO NOTHING;", (chunk_cid, psycopg2.Binary(found)))
                        conn.commit()
                        break
                except Exception:
                    continue

            if not found:
                conn.close()
                raise HTTPException(status_code=404, detail="Block not found")
            chunks.append(found)

    conn.close()
    full_file = join_chunks(chunks)
    name = manifest.get("filename", "file.bin")
    return Response(
        content=full_file,
        media_type="application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )
