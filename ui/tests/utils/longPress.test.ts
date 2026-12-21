import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { longPressHandler } from "../../src/utils/longPress";

/** An element with just the inline style API the press touches. */
function fakeElement() {
  const values = new Map<string, string>();
  return {
    style: {
      getPropertyValue: (name: string) => values.get(name) ?? "",
      setProperty: (name: string, value: string) => values.set(name, value),
      removeProperty: (name: string) => values.delete(name),
    },
    values,
  };
}

function pointer(type: string, fields: Record<string, unknown> = {}) {
  const event = new Event(type);
  const values = { pointerType: "touch", isPrimary: true, pointerId: 1, clientX: 0, clientY: 0 };
  for (const [key, value] of Object.entries({ ...values, ...fields })) {
    Object.defineProperty(event, key, { value });
  }
  return event as PointerEvent;
}

describe("longPressHandler", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.stubGlobal("window", new EventTarget());
  });
  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  it("fires once a touch is held for the delay, and blocks text selection meanwhile", () => {
    const element = fakeElement();
    const onLongPress = vi.fn();
    const down = pointer("pointerdown", { currentTarget: element });
    longPressHandler(onLongPress)(down);
    expect(element.values.get("user-select")).toBe("none");

    vi.advanceTimersByTime(400);
    expect(onLongPress).toHaveBeenCalledWith(down);

    window.dispatchEvent(pointer("pointerup"));
    expect(element.values.size).toBe(0);
  });

  it("ignores a mouse, which has right-click", () => {
    const onLongPress = vi.fn();
    longPressHandler(onLongPress)(
      pointer("pointerdown", { pointerType: "mouse", currentTarget: fakeElement() })
    );
    vi.advanceTimersByTime(1000);
    expect(onLongPress).not.toHaveBeenCalled();
  });

  it("is cancelled by an early release or a scroll-sized move", () => {
    const onLongPress = vi.fn();
    const start = longPressHandler(onLongPress);

    start(pointer("pointerdown", { currentTarget: fakeElement() }));
    window.dispatchEvent(pointer("pointerup"));

    start(pointer("pointerdown", { currentTarget: fakeElement() }));
    window.dispatchEvent(pointer("pointermove", { clientY: 30 }));

    vi.advanceTimersByTime(1000);
    expect(onLongPress).not.toHaveBeenCalled();
  });

  it("swallows the click that ends a fired press", () => {
    longPressHandler(vi.fn())(pointer("pointerdown", { currentTarget: fakeElement() }));
    vi.advanceTimersByTime(400);

    const click = new Event("click", { cancelable: true });
    window.dispatchEvent(click);
    expect(click.defaultPrevented).toBe(true);

    const nextClick = new Event("click", { cancelable: true });
    window.dispatchEvent(nextClick);
    expect(nextClick.defaultPrevented).toBe(false);
  });
});
