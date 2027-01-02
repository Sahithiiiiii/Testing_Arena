
from fastapi import FastAPI
from app.api.task_routes import router as task_router
from app.api.model_routes import router as model_router
from app.api.benchmark_routes import router as benchmark_router


app = FastAPI(
    title="AI Model Testing Arena",
    description="An intelligent platform for benchmarking and evaluating AI models.",
    version="1.0.0"
)


@app.get("/")
def home():
    return {
        "message": "Welcome to AI Model Testing Arena",
        "status": "running"
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "application": "AI Model Testing Arena"
    }


app.include_router(model_router)
app.include_router(task_router)
app.include_router(benchmark_router)