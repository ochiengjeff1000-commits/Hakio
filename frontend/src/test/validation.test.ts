import { checkPassword, emailOk, phoneError, usernameError } from "../utils/validation";

describe("validation", () => {
  it("validates emails", () => { expect(emailOk("a@b.co")).toBe(true); expect(emailOk("nope")).toBe(false); expect(emailOk("a@b")).toBe(false); });
  it.each(["ab", "1abc", "has space", "x..y", "x__y", "end_"])("rejects username %s", (u) => expect(usernameError(u)).toBeTruthy());
  it.each(["amina_o", "Amina.Otieno", "abc"])("accepts username %s", (u) => expect(usernameError(u)).toBeNull());
  it("phone is optional but validated when present", () => { expect(phoneError("")).toBeNull(); expect(phoneError("+254 700 000 000")).toBeNull(); expect(phoneError("abc")).toBeTruthy(); });
  it("scores passwords", () => {
    expect(checkPassword("short").score).toBeLessThan(2);
    expect(checkPassword("Tr1cky-Horse-Battery-77").score).toBe(4);
  });
});
