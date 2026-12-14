import { describe, expect, it } from "vitest";
import { homeFor, isStaffRole, isTokenUsable, tokenExpiry } from "./token";

const b64url = (o: object) => btoa(JSON.stringify(o)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
const jwt = (payload: object) => `${b64url({ alg: "HS256", typ: "JWT" })}.${b64url(payload)}.sig`;

describe("tokenExpiry", () => {
  it("reads exp (seconds) as milliseconds", () => {
    expect(tokenExpiry(jwt({ sub: "1", exp: 2_000_000_000 }))).toBe(2_000_000_000_000);
  });
  it("returns null for malformed tokens or missing exp", () => {
    expect(tokenExpiry("garbage")).toBeNull();
    expect(tokenExpiry("a.%%%.c")).toBeNull();
    expect(tokenExpiry(jwt({ sub: "1" }))).toBeNull();
  });
});

describe("isTokenUsable", () => {
  const now = 1_700_000_000_000;
  it("accepts unexpired tokens and rejects expired/near-expiry ones", () => {
    expect(isTokenUsable(jwt({ exp: now / 1000 + 3600 }), now)).toBe(true);
    expect(isTokenUsable(jwt({ exp: now / 1000 - 1 }), now)).toBe(false);
    expect(isTokenUsable(jwt({ exp: now / 1000 + 10 }), now)).toBe(false); // inside 30s skew
    expect(isTokenUsable(null, now)).toBe(false);
  });
});

describe("roles", () => {
  it("routes staff and customers to their own areas", () => {
    expect(isStaffRole("agent")).toBe(true);
    expect(isStaffRole("admin")).toBe(true);
    expect(isStaffRole("customer")).toBe(false);
    expect(homeFor("customer")).toBe("/portal/tickets");
    expect(homeFor("agent")).toBe("/agent/tickets");
  });
});
