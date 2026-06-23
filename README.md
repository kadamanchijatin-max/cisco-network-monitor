 Cisco IOS-XE Network Anomaly Detection Dashboard

A real-time network monitoring dashboard that uses Machine Learning to detect anomalies in Cisco IOS-XE device metrics.

## What it does
- Connects to a Cisco IOS-XE device via RESTCONF API
- Collects CPU usage, memory usage, and interface status every 30 seconds
- Trains an Isolation Forest ML model on the collected data
- Automatically triggers a red alert when network behaviour deviates from baseline

## Tech Stack
- **Cisco RESTCONF API** — pulls live telemetry from IOS-XE devices
- **Python + scikit-learn** — Isolation Forest anomaly detection model
- **Streamlit + Plotly** — live dashboard with real-time graphs
- **Pandas** — stores metrics in CSV for model training

## Project Structure

cisco-network-monitor/

├── api.py        # RESTCONF calls (CPU, memory, interfaces)

├── model.py      # Isolation Forest training + anomaly detection

├── app.py        # Streamlit dashboard

└── data/

└── metrics.csv
