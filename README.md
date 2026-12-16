# Mini-IPFS

## Запуск проекта
```bash
docker compose up -d --build
```

Swagger:
- Node 1: http://localhost:8001/docs
- Node 2: http://localhost:8002/docs
- Uploader: http://localhost:8003/docs

## Запуск тестов
```bash
pip install pytest httpx psycopg2-binary
pytest
```
