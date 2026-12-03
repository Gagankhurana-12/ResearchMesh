from fastapi import FastAPI

app=FastAPI(
    title="RESEARCH MESH API",
    description="Research Powered AI Intelligence Platform",
    version="1.0.0"

)

@app.get("/")
def home():
    return {
        "message":"Welcome to ResearchMesh API"
    }


@app.get("/health")
def health_check():
    return{
        "status":"healthy"
    }

