"""`python -m bondengine` starts the web app at http://localhost:8000"""
import uvicorn

if __name__ == "__main__":
    uvicorn.run("bondengine.api:app", host="0.0.0.0", port=8000)
