# PredictAI — Doctor Demonstration Guide

## 60-second introduction
PredictAI is a software prototype for industrial asset data management and maintenance analytics. It allows a maintenance engineer to register machines, enter readings manually or import CSV/XLSX data, inspect measurement statistics, flag unusual observations using an unsupervised machine-learning method, and record maintenance actions. A factory manager can review the registered assets and analysis history.

## Live demo sequence
1. Open `http://127.0.0.1:8000` and sign in as the Maintenance Engineer.
2. Open Machines and select Main Motor (`MTR-001`).
3. Point out that seed readings are marked `demo` and are generated solely for the software demonstration.
4. Import `data/demo/sample_motor_readings.csv` or add a manual reading.
5. Run analysis and open the saved report.
6. Explain the feature summary, unusual observations, and limitations notice.
7. Add a maintenance log entry.
8. Sign in as Factory Manager and show review-only access.
9. Export readings as CSV.

## Explain the AI correctly
- The current in-app AI function is Isolation Forest anomaly detection. It screens for unusual patterns in numeric readings.
- An anomaly is not a confirmed machine failure, a root-cause diagnosis, or a probability of failure.
- The optional AI4I script is a separate benchmark experiment using a synthetic public dataset. It trains Logistic Regression and Random Forest and reports precision, recall, F1, PR-AUC, ROC-AUC, and a confusion matrix.
- AI4I benchmark performance must not be presented as validated performance on the team's physical motor or on all industrial equipment. The feature set does not directly match the team's limited sensor measurements.

## Honest limitations to state
- The package is an academic MVP, not an industrially certified or safety-critical maintenance system.
- No ESP32/SCADA live connector is included in this software-only release.
- Multiple machine categories can be registered, but validated machine-specific failure models are not supplied for every category.
- Real-world performance requires suitable, labelled, time-aligned machine data and independent validation.
- The built-in records are generated demo data, not physical measurements.

## Likely questions
**Does it predict every machine failure?**  
No. It currently provides general data management and anomaly screening. Supervised failure prediction requires a validated model and compatible labelled data for the relevant machine family.

**Why support different machine types if the AI model is not universal?**  
The asset and data layers are designed to be extensible. Analytics are enabled only where the measurement schema and model are suitable; the platform does not pretend that one model fits every machine.

**What is the next research step?**  
Collect labelled readings from controlled experiments, define failure modes, establish sensor calibration and sampling procedures, then evaluate models on held-out real-machine data.
