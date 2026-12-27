# Docker's own command line tools, plus Python to serve the website
FROM docker:cli
RUN apk add --no-cache python3
COPY app /app
ENV PYTHONUNBUFFERED=1
EXPOSE 8090
CMD ["python3", "/app/server.py"]
