from fastapi import FastAPI

app = FastAPI(title="TCG Portfolio Tracker")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
