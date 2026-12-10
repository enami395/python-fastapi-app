from fastapi import FastAPI

from .config import settings

app = FastAPI(
    title=settings.APP_NAME,
    debug=settings.DEBUG
)

# test filtre
@app.get("/")
def root():
    return {"message": "Bonjour de Imane - version 2"}


@app.get("/health")
def health():
    return {"ok": True}


@app.get("/medicine")
def medicine():
    return {"medicines": ["paracetamol", "ibuprofene", "amoxicilline"]}
