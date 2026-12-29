from fastapi import FastAPI

app = FastAPI(
    title="CompatOps API",
    version="0.1.0",
    description="Enterprise hardware and software compatibility management.",
)


@app.get("/health", tags=["health"])
def health_check() -> dict[str, str]:
    return {"status": "ok"}
