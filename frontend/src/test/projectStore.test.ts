import { beforeEach, describe, expect, it } from "vitest";
import { clearCurrentProject, getCurrentProject, startNewProject, updateCurrentProject } from "@/lib/projectStore";

describe("current project store", () => {
  beforeEach(() => localStorage.clear());

  it("has no project until one is started", () => {
    expect(getCurrentProject()).toBeNull();
  });
  it("starting a project gives it a fresh local id each time (a new topic never reuses an old project)", () => {
    const a = startNewProject({ topic: "one" });
    const b = startNewProject({ topic: "two" });
    expect(a.localId).not.toBe(b.localId);
    expect(getCurrentProject()?.topic).toBe("two");
  });
  it("update merges fields and keeps the rest", () => {
    startNewProject({ topic: "space", tone: "casual" });
    updateCurrentProject({ tone: "formal", duration: "45" });
    expect(getCurrentProject()).toMatchObject({ topic: "space", tone: "formal", duration: "45" });
  });
  it("update with no project yet starts one", () => {
    updateCurrentProject({ topic: "x" });
    expect(getCurrentProject()?.localId).toBeTruthy();
  });
  it("clear removes it", () => {
    startNewProject({ topic: "x" });
    clearCurrentProject();
    expect(getCurrentProject()).toBeNull();
  });
  it("a damaged saved value is treated as no project, not an error", () => {
    localStorage.setItem("clipify_current_project", "{not json");
    expect(getCurrentProject()).toBeNull();
  });
});
