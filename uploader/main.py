import io
import os
import random
import httpx
from PIL import Image, ImageDraw
from fastapi import FastAPI

app = FastAPI(title="Uploader")
NODE_URL = os.getenv("IPFS_NODE_URL", "http://node1:8000")


@app.post("/upload-random")
async def create_and_send():
    # Рисуем простую цветную картинку 200x200
    color = (random.randint(0, 255), random.randint(0, 255), random.randint(0, 255))
    img = Image.new("RGB", (200, 200), color=color)
    draw = ImageDraw.Draw(img)
    draw.rectangle([40, 40, 120, 120], fill=(255, 255, 255))

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    img_bytes = buf.getvalue()

    async with httpx.AsyncClient() as client:
        res = await client.put(
            f"{NODE_URL}/files",
            files={"file": ("pic.png", img_bytes, "image/png")},
        )
        return res.json()
