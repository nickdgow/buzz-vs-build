# The Buzz vs. Build web app. The data files are not copied in:
# docker-compose.yml mounts the server's data/ folder at /app/data.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
# Run the Try chips' searches on the first page load, so later chip clicks are instant.
ENV BUZZ_VS_BUILD_WARM_CHIPS=1
WORKDIR /app

COPY requirements-app.txt .
RUN pip install --no-cache-dir -r requirements-app.txt

COPY .streamlit/ .streamlit/
COPY core/ core/
COPY pipeline/ pipeline/
COPY app/ app/

# Run as an ordinary user, not root. User ID 1000 matches the server's default
# user, so the app can write the search log into the mounted data folder.
RUN useradd --uid 1000 --create-home appuser
USER appuser

EXPOSE 8501
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8501/_stcore/health')"
# No file watcher: it rescans the code for every new visitor, which only helps while
# editing. Without it, 25 visitors at once drew Home about 5x faster (Dec 21).
CMD ["python", "-m", "streamlit", "run", "app/streamlit_app.py", \
     "--server.port=8501", "--server.address=0.0.0.0", "--server.fileWatcherType=none"]
