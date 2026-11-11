// @vitest-environment jsdom
import React from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { App } from "./main";

const brief =
  "A bicycle shop needs reservation booking, cancellation and returns.";
const draft = {
  title: "Bicycle rental",
  summary: brief,
  requirements: [
    {
      id: "R1",
      kind: "operation",
      description: "Create a reservation",
      source: brief,
      scenarios: ["A valid request succeeds"],
    },
  ],
  questions: [
    { id: "Q1", question: "Who can book?", answer: "", blocking: true },
  ],
  assumptions: [
    { id: "A1", description: "Use UTC timestamps", status: "pending" },
  ],
};
let project: any;
let requests: { url: string; method: string; body: any }[];
beforeEach(() => {
  project = {
    id: "project-1",
    mode: "sample",
    sample: "rental",
    brief,
    revision: 0,
    draft: null,
    confirmed: [],
  };
  requests = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = init?.method || "GET";
      const body = init?.body ? JSON.parse(String(init.body)) : undefined;
      requests.push({ url, method, body });
      let value: any;
      if (url === "/api/examples")
        value = { rental: { title: "Bicycle rental", brief } };
      else if (url === "/api/health")
        value = { gemini_configured: false, model: "test", mock: null };
      else if (url === "/api/projects" && method === "GET") value = [];
      else if (url === "/api/projects" && method === "POST") value = project;
      else if (url.endsWith("/analysis"))
        value = {
          id: "analysis-1",
          status: "queued",
          step: "Queued",
          usage: [],
        };
      else if (url === "/api/jobs/analysis-1") {
        project = { ...project, draft: structuredClone(draft), revision: 1 };
        value = {
          id: "analysis-1",
          status: "succeeded",
          step: "Complete",
          usage: [],
        };
      } else if (url.endsWith("/artifacts")) value = [];
      else if (url.endsWith("/requirements") && method === "PUT") {
        project = {
          ...project,
          draft: body.draft,
          revision: project.revision + 1,
        };
        value = project;
      } else if (url.endsWith("/requirements/confirm")) {
        project = {
          ...project,
          revision: project.revision + 1,
          confirmed: [{ version: 1, draft: project.draft }],
        };
        value = project;
      } else if (url.endsWith("/generations"))
        value = {
          id: "generation-1",
          status: "queued",
          step: "Designing the API",
          usage: [],
        };
      else if (url === "/api/jobs/generation-1")
        value = {
          id: "generation-1",
          status: "running",
          step: "Designing the API",
          usage: [],
        };
      else if (url === "/api/projects/project-1") value = project;
      else throw Error("Unexpected request " + method + " " + url);
      return new Response(JSON.stringify(value), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    }),
  );
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});
describe("guided workflow without a browser", () => {
  it("labels sample mode and keeps custom briefs read-only", async () => {
    render(<App />);
    const input = await screen.findByLabelText("Business brief");
    await waitFor(() =>
      expect((input as HTMLTextAreaElement).value).toBe(brief),
    );
    expect((input as HTMLTextAreaElement).readOnly).toBe(true);
    expect(screen.getByText(/Recorded examples/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Use Gemini" }));
    expect((input as HTMLTextAreaElement).readOnly).toBe(false);
    expect(
      (
        screen.getByRole("button", {
          name: /Clarify my brief/,
        }) as HTMLButtonElement
      ).disabled,
    ).toBe(true);
  });
  it("polls analysis, blocks unresolved decisions and submits confirmed requirements", async () => {
    render(<App />);
    await waitFor(() =>
      expect(
        (screen.getByLabelText("Business brief") as HTMLTextAreaElement).value,
      ).toBe(brief),
    );
    fireEvent.click(screen.getByRole("button", { name: /Clarify my brief/ }));
    const answer = await screen.findByLabelText(
      /Who can book/,
      {},
      { timeout: 4000 },
    );
    const generate = screen.getByRole("button", {
      name: /Confirm & generate API/,
    }) as HTMLButtonElement;
    expect(generate.disabled).toBe(true);
    fireEvent.change(answer, { target: { value: "Staff may book." } });
    fireEvent.change(screen.getByLabelText("Use UTC timestamps"), {
      target: { value: "accepted" },
    });
    expect(generate.disabled).toBe(false);
    fireEvent.click(generate);
    await waitFor(() =>
      expect(requests.some((r) => r.url.endsWith("/generations"))).toBe(true),
    );
    const saved = requests.find(
      (r) => r.url.endsWith("/requirements") && r.method === "PUT",
    );
    expect(saved?.body.draft.questions[0].answer).toBe("Staff may book.");
    expect(requests.find((r) => r.url.endsWith("/generations"))?.body).toEqual({
      requirements_version: 1,
    });
  });
});
