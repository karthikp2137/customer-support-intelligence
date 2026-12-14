import { describe, expect, it } from "vitest";
import { buildQuery, errorMessage } from "./client";

describe("errorMessage", () => {
  it("uses FastAPI string detail", () => {
    expect(errorMessage(409, { detail: "Email already registered" })).toBe("Email already registered");
  });
  it("formats 422 validation arrays with field names", () => {
    const body = {
      detail: [
        { loc: ["body", "password"], msg: "String should have at least 8 characters" },
        { loc: ["body", "email"], msg: "Value error, value is not a valid email address" },
      ],
    };
    expect(errorMessage(422, body)).toBe(
      "password: String should have at least 8 characters; email: value is not a valid email address",
    );
  });
  it("falls back for network and server errors", () => {
    expect(errorMessage(0, null)).toMatch(/reach the server/);
    expect(errorMessage(500, null)).toMatch(/server had a problem/);
    expect(errorMessage(404, {})).toBe("Request failed (404)");
  });
});

describe("buildQuery", () => {
  it("drops empty values but keeps false (needs_review=false is meaningful)", () => {
    expect(buildQuery({ status: "open", q: "", priority: undefined, sentiment: null, needs_review: false, limit: 20 })).toBe(
      "?status=open&needs_review=false&limit=20",
    );
    expect(buildQuery({})).toBe("");
    expect(buildQuery()).toBe("");
  });
  it("encodes values", () => {
    expect(buildQuery({ q: "log in & pay" })).toBe("?q=log+in+%26+pay");
  });
});
