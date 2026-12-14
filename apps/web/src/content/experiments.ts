import type { ExperimentCategory, ExperimentRecord } from "./types";

// `inline` is the lower-case form used after the language, for example "Python, libraries".
export const EXPERIMENT_CATEGORIES: ReadonlyArray<{ id: ExperimentCategory; label: string; inline: string }> = [
  { id: "agents", label: "Agents and MCP", inline: "agents and MCP" },
  { id: "libraries", label: "Libraries", inline: "libraries" },
  { id: "apps", label: "Apps", inline: "apps" },
  { id: "ml", label: "ML projects", inline: "ML projects" },
];

export const experimentUrl = (name: string): string => `https://github.com/SubaashNair/${name}`;
export const experimentLink = (e: ExperimentRecord): string => e.url ?? experimentUrl(e.name);

export const experiments: readonly ExperimentRecord[] = [
  { name: "documentation-mcp-server", category: "apps", language: "JavaScript", tile: 5, description: "An Express REST API and web UI for up-to-date documentation of popular libraries, with search and scheduled updates." },
  { name: "matomari", private: true, category: "agents", language: "macOS", tile: 6, description: "A native file explorer with an agent inside, and an importance score for every file built from how you actually use it." },
  { name: "exam_monitor_swift", category: "apps", language: "Rust", tile: 7, description: "Local network exam proctoring: the proctor sees every student's screen live and students join with a class code, with no accounts or internet. A Tauri and Rust app for Windows, macOS and Linux." },
  { name: "CU5_project_dashboard", private: true, category: "apps", language: "Python", tile: 8, description: "Monitors student repositories with GitHub activity, file evidence and requirement-based completion estimates." },
  { name: "ml-review", category: "libraries", language: "Python", tile: 9, description: "Extended evaluation metrics for scikit-learn models." },
  { name: "OutlierCleaner", category: "libraries", language: "Python", tile: 10, description: "Detects and removes outliers using several statistical methods." },
  { name: "StatClean", category: "libraries", language: "Python", tile: 11, description: "Statistical data cleaning and outlier handling." },
  { name: "OptimRL", category: "libraries", language: "Python", tile: 12, description: "Reinforcement learning optimisation experiments." },
  { name: "GRPOptim", category: "libraries", language: "Python", tile: 13, description: "GRPO training experiments." },
  { name: "pima-diabetes-mlflow", url: "https://huggingface.co/spaces/noir1112/pima-diabetes-mlflow", category: "ml", language: "Python", tile: 14, description: "Train, register, serve and ship a classifier end to end with MLflow, Docker and Streamlit." },
  { name: "Land-subsidence-Prediction", private: true, category: "ml", language: "Python", tile: 15, description: "Forecasts land subsidence in the Klang Valley from geospatial and temporal data." },
  { name: "Taiwan-Real-Estate-Price-Prediction-App", category: "ml", language: "Python", tile: 16, description: "Predicts property prices with a scikit-learn model behind a Gradio app." },
  { name: "Qwen3-4B-Tutor", url: "https://huggingface.co/noir1112/Qwen3-4B-Tutor-lora", category: "ml", language: "Python", tile: 17, description: "A small LoRA fine-tune of Qwen3-4B that explains STEM and maths step by step, with a GGUF build for local use. Held-out loss 1.74 to 0.91; style fit only, not a benchmark." },
  { name: "employee-kpi-predictor", url: "https://huggingface.co/spaces/noir1112/employee-kpi-predictor", category: "ml", language: "Python", tile: 18, description: "Predicts whether an employee will meet more than 80% of their KPIs from profile and performance history: a RandomForest trained at startup, served through a Gradio app on Hugging Face Spaces." },
  { name: "marimo-ipynb", category: "libraries", language: "Python", tile: 19, description: "Read-only Jupyter notebook previews for marimo: renders saved Markdown, code, outputs and plots without executing or rewriting the notebook." },
];

// An experiment without a description is not listed anywhere.
export const listedExperiments: readonly ExperimentRecord[] = experiments.filter((e) => e.description.trim().length > 0);
