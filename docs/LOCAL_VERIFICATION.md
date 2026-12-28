# Local verification handoff

## Run the checks

```sh
python -m pip install -r requirements.txt pytest
LITELLM_LOCAL_MODEL_COST_MAP=True python -m pytest -q
docker compose --env-file .env.example config --quiet --no-env-resolution
```

The tests use real document parsers and chunking over the sample corpus, local Qdrant dense retrieval with controlled vectors and reranker responses, and the actual Streamlit script. The Streamlit tests check the missing-configuration message and chat state across reruns using a substitute assistant. A separate loopback server check returned HTTP 200 for the app shell and `ok` from `/_stcore/health`.

The prior Dockerfile referenced an excluded script that was absent from the build context. Each local `COPY` source now resolves to a tracked file or directory. Compose configuration validation passed. An image build and container boot still need a running Docker engine and access to the image registry, package index, and BM25 model.

## Remaining checks

Run a configured end-to-end session before relying on this deployment. Live GCS, Qdrant hybrid search, Jina, Vertex AI, the Groq fallback, guardrails, Google OAuth, hosted CI, and Cloud Run have yet to be verified here. Final answer citations are model output, beyond the excerpt checks exercised by the retrieval tests. Review the app's local open mode and Cloud Run authentication setup before exposing the service.

The repository was published publicly on the owner's explicit instruction. Source attribution is retained; no upstream license is asserted. The sample corpus comes from the public upstream Academy project, including the eight non-HR reliability examples. No company-specific user documents or configured credentials were added. Hosted CI reruns the offline tests on Python 3.13.
