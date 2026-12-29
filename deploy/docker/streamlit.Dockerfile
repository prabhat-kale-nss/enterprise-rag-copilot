FROM python:3.13-slim
WORKDIR /app
COPY constraints.txt ./
RUN pip install --no-cache-dir streamlit httpx -c constraints.txt && useradd --uid 10001 --create-home copilot
COPY streamlit_app ./streamlit_app
USER 10001
EXPOSE 8501
CMD ["streamlit", "run", "streamlit_app/app.py", "--server.address=0.0.0.0", "--server.headless=true", "--browser.gatherUsageStats=false"]