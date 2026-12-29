from fastapi import FastAPI

app = FastAPI(
    title="AI Model Testing Arena",
    description="An intelligent platform for benchmarking and evaluating AI models",
    version="1.0.0"
)


@app.get("/")
def home():
    return {
        "message": "Welcome to AI Model Testing Arena",
        "status": "running"
    }


@app.get("/health")
def health():
    return {
        "status": "healthy"
    }