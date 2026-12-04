# Local n8n demonstration

This variant exercises the same report-window validation, GitHub response handling, aggregation, summary validation, and delivery path in an actual n8n instance. It replaces GitHub and Anthropic with a local HTTP fixture and replaces SMTP with a local capture endpoint. It contains no API keys, sends no external requests, and sends no email.

## Run

1. Start the official n8n Docker image and mount this directory at `/demo`:

   ```sh
   docker run -d --rm --name n8n-demo \
     -p 127.0.0.1:5678:5678 \
     -v "$PWD/weekly-dev-summary/demo:/demo" \
     docker.n8n.io/n8nio/n8n:2.31.4
   ```

2. Start the fixtures in n8n's network namespace. This keeps the mock server isolated from the host network:

   ```sh
   docker run -d --rm --name n8n-demo-fixtures \
     --network container:n8n-demo \
     -v "$PWD/weekly-dev-summary/demo:/demo:ro" \
     python:3.12-alpine python /demo/mock_server.py
   ```

3. Import and execute the demo workflow. The alternate task-runner port avoids colliding with a concurrently running editor instance:

   ```sh
   docker exec n8n-demo n8n import:workflow --input=/demo/weekly-dev-summary-demo.json
   docker exec -e N8N_RUNNERS_BROKER_PORT=5680 n8n-demo \
     n8n execute --id=ce3d131a-96b5-4883-8bbc-bafe9d5b75eb
   ```

4. Confirm the CLI reports a successful execution and inspect the captured message:

   ```sh
   docker logs n8n-demo-fixtures
   ```

The fixture timestamps are generated at request time so the sample commit, issue, and pull request fall inside the seven-day window. `sample-execution.json` records the successful 10-node run. To stop both containers, run `docker stop n8n-demo-fixtures n8n-demo`.
