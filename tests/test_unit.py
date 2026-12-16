import sys
import json
sys.path.append("node")
from main import cut_file, get_hash, make_manifest, join_chunks

def test_cut():
    data = b"1234567890"
    chunks = cut_file(data, size=4)
    assert chunks == [b"1234", b"5678", b"90"]

def test_hash():
    assert get_hash(b"abc") == get_hash(b"abc")
    assert get_hash(b"abc") != get_hash(b"abd")

def test_manifest_and_join():
    text = b"Privet mir! " * 200
    chunks = cut_file(text, size=100)
    cids = [get_hash(c) for c in chunks]

    m_cid, m_raw = make_manifest("hello.txt", cids)
    m_data = json.loads(m_raw)

    assert len(m_cid) == 64
    assert m_data["chunks"] == cids
    assert join_chunks(chunks) == text
