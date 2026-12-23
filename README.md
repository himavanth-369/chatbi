# ChatBi

**AI predictive business intelligence chatbot.** Upload business data, explore it in a dashboard, forecast a measure, flag unusual values and ask questions in plain English, with the language model running locally.

> **Status:** source code and screenshots are being added to this repository. The setup steps below will be checked against the code once it is here.

## What it does

| Area | What you get |
|---|---|
| Overview | Upload a dataset, preview it and view an automatically generated dashboard |
| Forecasting | Linear Regression, ARIMA or Prophet over a chosen horizon, with MAE and RMSE |
| Anomaly detection | Z-score, Isolation Forest, or both, with flagged points marked on the chart |
| Chat | Ask questions about the data through a local model served by Ollama |

## How it works

```mermaid
flowchart LR
    A[Dataset] --> B[Pandas]
    B --> C[Dashboard]
    B --> D[Forecasting]
    B --> E[Anomaly detection]
    B --> F[Chat with local model]
```

The design rule: numbers come from Python (Pandas and the forecasting and detection modules). The language model handles the conversation and explains results.

## Tech stack

Python, Streamlit, Pandas, scikit-learn, statsmodels, Prophet, Ollama (Gemma 3 1B). Earlier iterations used Flask and TinyLlama through llama.cpp.

## Run locally

```bash
pip install -r requirements.txt
ollama pull gemma3:1b
ollama serve          # skip if Ollama is already running
streamlit run app.py
```

Then open `http://localhost:8501`.

## Screenshots

Coming with the code.

<!-- After adding images to docs/screenshots, move these lines out of this comment.
![Overview](docs/screenshots/overview.png)
![Forecasting](docs/screenshots/forecasting.png)
![Anomaly detection](docs/screenshots/anomaly.png)
![Chat](docs/screenshots/chat.png)
-->

## Current limitations

- CSV is the tested input format. XLSX support is not yet verified.
- Forecasts are estimates, and flagged anomalies are statistical outliers, not confirmed errors.
