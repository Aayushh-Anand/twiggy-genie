
from fastapi import FastAPI

app = FastAPI(
    title="Twiggy Genie API",
    description=(
        "AI-powered food ordering platform "
        "with MCP integration."
    ),
    version="0.1.0",
)

@app.get("/")
def root():
    return {
        "name": "Twiggy Genie",
        "version": "0.1.0",
        "status": "running",
    }

@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "service": "twiggy-commerce-api",
    }