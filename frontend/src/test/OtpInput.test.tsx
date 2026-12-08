import { useState } from "react";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { OtpInput } from "../components/ui";

function Harness({ onComplete }: { onComplete?: (v: string) => void }) {
  const [v, setV] = useState("");
  return <OtpInput value={v} onChange={setV} onComplete={onComplete} />;
}
const box = (i: number) => screen.getByLabelText(`Digit ${i} of 6`) as HTMLInputElement;

describe("OtpInput", () => {
  it("renders six accessible boxes with a numeric keypad and autofill hint", () => {
    render(<Harness />);
    expect(screen.getByRole("group", { name: /6-digit verification code/i })).toBeInTheDocument();
    expect(screen.getAllByRole("textbox")).toHaveLength(6);
    expect(box(1)).toHaveAttribute("inputmode", "numeric");
    expect(box(1)).toHaveAttribute("autocomplete", "one-time-code");
  });
  it("auto-advances while typing and reports completion once", async () => {
    const done = vi.fn(); const u = userEvent.setup();
    render(<Harness onComplete={done} />);
    await u.keyboard("123456");
    expect(box(6).value).toBe("6"); expect(done).toHaveBeenCalledTimes(1); expect(done).toHaveBeenCalledWith("123456");
  });
  it("ignores non-digits", async () => {
    const u = userEvent.setup(); render(<Harness />);
    await u.keyboard("ab1"); expect(box(1).value).toBe("1"); expect(box(2).value).toBe("");
  });
  it("accepts a pasted code", async () => {
    const done = vi.fn(); const u = userEvent.setup(); render(<Harness onComplete={done} />);
    await u.click(box(1)); await u.paste("654 321");
    expect(done).toHaveBeenCalledWith("654321"); expect(box(3).value).toBe("4");
  });
  it("backspace moves to the previous box", async () => {
    const u = userEvent.setup(); render(<Harness />);
    await u.keyboard("12"); await u.keyboard("{Backspace}");
    expect(box(2).value).toBe(""); expect(box(1).value).toBe("1");
  });
});
