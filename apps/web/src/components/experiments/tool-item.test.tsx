import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { experiments } from "@/content/experiments";

import { ToolItem } from "./tool-item";

const find = (name: string) => experiments.find((e) => e.name === name)!;

describe("ToolItem", () => {
  it("links public repositories", () => {
    render(<ToolItem experiment={find("ml-review")} />);
    expect(screen.getByRole("link", { name: "ml-review" })).toHaveAttribute("href", "https://github.com/SubaashNair/ml-review");
  });

  it("links the exam monitor repository and the Hugging Face model", () => {
    render(<ToolItem experiment={find("exam_monitor_swift")} />);
    expect(screen.getByRole("link", { name: "exam_monitor_swift" })).toHaveAttribute("href", "https://github.com/SubaashNair/exam_monitor_swift");
    render(<ToolItem experiment={find("Qwen3-4B-Tutor")} />);
    expect(screen.getByRole("link", { name: "Qwen3-4B-Tutor" })).toHaveAttribute("href", "https://huggingface.co/noir1112/Qwen3-4B-Tutor-lora");
  });

  it("links the two Hugging Face Spaces and the marimo-ipynb repository", () => {
    render(<ToolItem experiment={find("pima-diabetes-mlflow")} />);
    expect(screen.getByRole("link", { name: "pima-diabetes-mlflow" })).toHaveAttribute("href", "https://huggingface.co/spaces/noir1112/pima-diabetes-mlflow");
    render(<ToolItem experiment={find("employee-kpi-predictor")} />);
    expect(screen.getByRole("link", { name: "employee-kpi-predictor" })).toHaveAttribute("href", "https://huggingface.co/spaces/noir1112/employee-kpi-predictor");
    render(<ToolItem experiment={find("marimo-ipynb")} />);
    expect(screen.getByRole("link", { name: "marimo-ipynb" })).toHaveAttribute("href", "https://github.com/SubaashNair/marimo-ipynb");
  });

  it("shows private repositories as plain text, labelled private", () => {
    const { container } = render(<ToolItem experiment={find("matomari")} />);
    expect(screen.getByRole("heading", { name: "matomari" })).toBeInTheDocument();
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
    expect(container.querySelector(".lang")).toHaveTextContent("macOS, agents and MCP, private repository");
  });
});
