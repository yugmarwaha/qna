# RAG Evaluation Kit

Tools to measure the RAG auto-responder and to compare RAG configurations against each other.
The harness drives the staff dry-run endpoint `POST /api/courses/{course_id}/rag/compare`, which
runs the full pipeline and writes no posts.

## What's here

| Path | What it is |
|---|---|
| `sample_data/` | A small synthetic corpus for a fictional course: a syllabus and a schedule page (HTML), Markdown docs from two assignment repositories and a three-page lecture PDF. |
| `ground_truth.json` | 14 questions, each with the expected source and (for 13 of them) an expected answer from `sample_data/` or from the threads seeded by `scripts/seed_demo.py`. Question `q14` is out of scope on purpose: the pipeline should return no match instead of guessing. |
| `calibration.json` | A separate set of in-scope and out-of-scope questions for picking the similarity threshold, so the threshold is not tuned on the test set. |
| `configs.example.json` | A template with a baseline configuration and one comparison per axis. Copy it to `configs.json` (ignored by Git) and edit it. |
| `compare_harness.py` | Queries (never ingests) every question against the baseline, then against each one-axis comparison, and writes `report.json` and `report.md` (both ignored by Git). |
| `calibrate.py` | Prints the top-1 similarity score of each calibration question and suggests a threshold. |

## Why `sample_data/` is uploaded, not fetched

The comparison is about chunking, embedding, retrieval and generation *configurations*, not
about the URL-fetching or Git-cloning code. Uploading `sample_data/` through the file-upload path
gives the pipeline realistic content (HTML with navigation noise, Markdown structure, a PDF) with
no network access and no GitLab token, so runs are reproducible.

## One factor at a time

Each comparison changes exactly one axis away from a fixed **baseline**. Chunking configuration
and embedding model are fixed when content is **ingested**. Similarity threshold, system prompt and
generation model are chosen per **query**. The harness only queries, so the ingestion-time
comparisons need a manual step first:

1. **Ingest `sample_data/` once per ingestion profile** that the comparisons need, from the staff
   app's Resources page. Each profile is a separate, named copy of the ingested content.
   - `sample_data/web/syllabus.html` and `sample_data/web/schedule.html` as syllabus and schedule
     resources.
   - A zip of `sample_data/repo/` as a repository resource. `scripts/build_eval_zip.sh` builds it.
   - Historical Q&A needs no action. It reads the board's own seeded threads.
   - At minimum, ingest three profiles: `sliding-window` with the baseline embedding model,
     `type-tailored` with the same model (the chunking axis), and `sliding-window` with the
     alternate embedding model (the embedding axis).
2. **Copy `configs.example.json` to `configs.json`.** Set `course_id`, define `baseline` once, and
   list one `comparisons` entry per axis.
3. **Pull every generation model that `configs.json` names** into Ollama. The endpoint never
   pulls a model.
4. **Run the harness:**
   ```bash
   python eval/compare_harness.py
   ```
   It warns (and still runs) if a comparison changes more or fewer than one field.
5. **Read `eval/report.md`.** For each run it gives a deterministic retrieval-hit rate, the
   no-match accuracy, each question's actual and expected answer side by side, and the CPU and
   time metrics the endpoint reported. The system-prompt and generation-model comparisons retrieve
   the same chunks as the baseline, so their effect shows only in the answers and the timings.

The OFAT design shows each axis's isolated effect. It does not show interactions between axes.

## Running against a deployment

Your local `.env` holds your development password, so pass the deployment's values with the
`HARNESS_` prefix, which always wins over `.env`:

```bash
HARNESS_BASE_URL=http://<host> HARNESS_ADMIN_PASSWORD='<admin password>' \
    python eval/compare_harness.py
```

The deployment needs its own copy of everything the comparison uses: the ingested profiles and
the pulled generation models.
